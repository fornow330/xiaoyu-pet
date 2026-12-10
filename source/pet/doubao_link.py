# -*- coding: utf-8 -*-
"""发现本机的豆包桌面端，并把小羽的 MCP 服务挂成它的自定义连接器。

豆包的「自定义连接器」是客户端里的表单（HTTP / STDIO），配置跟随账号，本地没有
可以直接写的 json 文件。所以这里只负责三件能确定的事：

- 找到豆包装在哪、现在跑没跑（psutil 查进程 + 常见路径兜底）；
- 给出要填的几行（服务器名称 / 传输类型 / 本机 URL）；
- 记住"豆包真的调过我"——豆包一旦调用 `pet_doubao`，连接就算成立，
  不需要再去它的配置里猜。
"""
from __future__ import annotations

import os
import time

CONNECTOR_NAME = "小羽桌宠"
TRANSPORT = "HTTP"
PROBE_CACHE_SEC = 8.0

# 用户常把豆包装在 D 盘的 soft 下（本机就是），也照顾默认安装位置
_EXE_HINTS = (
    r"D:\soft\Doubao\app\Doubao.exe",
    os.path.join(os.environ.get("LOCALAPPDATA") or "", "Doubao", "app", "Doubao.exe"),
    r"C:\Program Files\Doubao\Doubao.exe",
    r"C:\Program Files (x86)\Doubao\Doubao.exe",
)

_cache = {"at": 0.0, "exe": "", "running": False}


def _psutil():
    try:
        import psutil
        return psutil
    except Exception:  # noqa: BLE001
        return None


def probe(force=False):
    """一次画像：豆包装在哪、开没开。8 秒内复用，别每次开菜单都扫进程。"""
    now = time.monotonic()
    if not force and _cache["at"] and now - _cache["at"] < PROBE_CACHE_SEC:
        return dict(_cache)
    exe = ""
    running = False
    ps = _psutil()
    if ps is not None:
        try:
            for p in ps.process_iter(["name", "exe"]):
                info = p.info or {}
                if str(info.get("name") or "").lower() == "doubao.exe":
                    running = True
                    exe = str(info.get("exe") or "")
                    break
        except Exception:  # noqa: BLE001
            _ = None
    if not exe:
        for path in _EXE_HINTS:
            if path and os.path.isfile(path):
                exe = path
                break
    _cache.update({"at": now, "exe": exe, "running": running})
    return dict(_cache)


def ensure_running():
    """没开就帮她开起来。返回 (ok, exe)。"""
    info = probe(force=True)
    if info.get("running"):
        return True, info.get("exe") or ""
    exe = info.get("exe") or ""
    if not exe:
        return False, ""
    try:
        os.startfile(exe)
        return True, exe
    except Exception:  # noqa: BLE001
        return False, exe


def connector_spec(url=""):
    """贴进豆包「新建自定义连接器」表单的几行，抄一遍就能填。"""
    url = str(url or "")
    return {
        "name": CONNECTOR_NAME,
        "transport": TRANSPORT,
        "url": url,
        "headers": "",
        "lines": [
            "服务器名称：%s" % CONNECTOR_NAME,
            "传输类型：%s" % TRANSPORT,
            "服务器 URL：%s" % (url or "（先把 MCP 服务打开）"),
            "自定义 Headers：留空",
        ],
        "steps": [
            "打开豆包 → 左侧「插件·技能·伙伴」",
            "右上角「+ 添加」→「新建自定义连接器」",
            "服务器名称填「%s」，传输类型选 %s" % (CONNECTOR_NAME, TRANSPORT),
            "服务器 URL 粘贴上面的本机地址，Headers 留空后保存",
            "点开卡片看到 pet_status 等工具，就是连上了",
        ],
        "pick_check": "点开连接器卡片，工具列表里应有 pet_status、pet_act、pet_say",
    }


def copy_text(url=""):
    """复制到剪贴板的整段文字；没有地址时也给出获取办法。"""
    spec = connector_spec(url)
    head = "小羽桌宠 · 豆包自定义连接器"
    body = "\n".join(spec["lines"]) + "\n\n填法：\n" + "\n".join(
        "%d. %s" % (i + 1, s) for i, s in enumerate(spec["steps"]))
    return head + "\n\n" + body
