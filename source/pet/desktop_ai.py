"""把桌宠办不到的桌面任务，转交给已安装的桌面 AI 客户端。

目前打通的是文心（Electron + Chromium）：启动时带 --remote-debugging-port，
之后用 Chrome DevTools 协议直接读写页面里的输入框和回答气泡，不依赖鼠标坐标，
也不会因为窗口缩放/DPI 变化点错位置。

如果客户端没开调试端口，就把它重启一次带端口；之后缓存连接，不再反复重启。
"""
import asyncio
import json
import os
import softlog
import subprocess
import time
import urllib.parse
import urllib.request

WENXIN_EXE = r"D:\soft\wenxin\文心.exe"
WENXIN_PORT = 9222

_READY = {"wenxin": False}
_LAUNCHED = [None]
_LAST_ERROR = [""]
_START_WAIT = 12.0


def _set_error(msg):
    _LAST_ERROR[0] = str(msg or "")


def last_error():
    return _LAST_ERROR[0]


def _page_list(port):
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d/json" % port, timeout=3) as r:
            return json.loads(r.read().decode("utf-8", "ignore"))
    except Exception:
        return []


def _open_new_page(url="https://xiaoyan.baidu.com"):
    """调试端口开着但没打开小言页面时，新开一个标签页，别去杀用户正在用的客户端。"""
    base = "http://127.0.0.1:%d/json/new?%s" % (WENXIN_PORT, urllib.parse.quote(url, safe=""))
    for method in ("PUT", "GET"):
        try:
            req = urllib.request.Request(base, method=method)
            with urllib.request.urlopen(req, timeout=3) as r:
                r.read(4096)
            return True
        except Exception:
            continue
    return False


def _wenxin_page():
    for p in _page_list(WENXIN_PORT):
        if p.get("type") == "page" and "xiaoyan.baidu.com" in (p.get("url") or ""):
            return p.get("webSocketDebuggerUrl")
    return None


def _wenxin_pid():
    """找正在运行的文心进程；返回 PID 或 0，不启动也不杀进程。"""
    try:
        import psutil
        for proc in psutil.process_iter(["pid", "name", "exe"]):
            try:
                info = proc.info or {}
                name = os.path.basename(str(info.get("name") or ""))
                exe = os.path.basename(str(info.get("exe") or ""))
                if name.lower() in ("wenxin.exe", "文心.exe") or exe.lower() in ("wenxin.exe", "文心.exe"):
                    return int(info.get("pid") or proc.pid)
            except Exception:
                continue
    except Exception:
        softlog.log_exception("desktop_ai._wenxin_pid.psutil", gap=60)
    # psutil 不在时退回 tasklist；这里只探测，不执行任何结束进程的操作。
    try:
        out = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq 文心.exe", "/NH"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=3,
            text=True, encoding="utf-8", errors="ignore",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout or ""
        low = out.lower()
        if "wenxin.exe" in low or "文心.exe" in out:
            return 1
    except Exception:
        softlog.log_exception("desktop_ai._wenxin_pid.tasklist", gap=60)
    return 0


def _launch_wenxin():
    """只启动我们自己新开的文心实例，返回 Popen；不动用户已经在用的客户端。"""
    try:
        p = subprocess.Popen(
            [WENXIN_EXE, "--remote-debugging-port=%d" % WENXIN_PORT,
             "--force-renderer-accessibility"],
            cwd=os.path.dirname(WENXIN_EXE),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        _LAUNCHED[0] = p
        return p
    except Exception:
        return None


def _stop_launched(p):
    """启动失败时只收拾我们自己拉起来的进程，避免误伤用户正在聊的窗口。"""
    if p is None:
        return
    try:
        if p.poll() is None:
            p.terminate()
            p.wait(timeout=2)
    except Exception:
        try:
            p.kill()
        except Exception:
            softlog.log_exception("desktop_ai._stop_own_wenxin.kill", gap=60)


def _wait_for_page(seconds):
    deadline = time.time() + float(seconds)
    while time.time() < deadline:
        if _wenxin_page():
            return True
        time.sleep(0.5)
    return False


def ensure_wenxin():
    """确保文心在跑且带调试端口。返回 True 表示可用。

    如果文心已经在跑但没开调试端口，不自动强杀用户客户端；让用户手动退出后
    再重试。只有我们新拉起的实例启动失败时，才关掉这个实例。
    """
    _set_error("")
    if _READY["wenxin"] and _wenxin_page():
        return True
    if _wenxin_page():
        _READY["wenxin"] = True
        return True

    # 端口通但当前页面不是小言：新开标签页即可，不动用户正在聊的窗口。
    if _page_list(WENXIN_PORT):
        if _open_new_page() and _wait_for_page(4.0):
            _READY["wenxin"] = True
            return True
        _set_error("文心调试端口开着，但没能打开小言页面；请手动打开后重试。")
        return False

    if not os.path.exists(WENXIN_EXE):
        _set_error("没找到文心客户端：%s" % WENXIN_EXE)
        return False
    if _wenxin_pid():
        _set_error("检测到文心正在运行，但没有开调试端口。"
                   "请先手动退出文心，再让小羽重试；小羽不会强制关掉你的聊天窗口。")
        return False

    p = _launch_wenxin()
    if p is None:
        _set_error("文心启动失败，请检查安装路径。")
        return False
    if _wait_for_page(_START_WAIT):
        _READY["wenxin"] = True
        return True
    _stop_launched(p)
    _LAUNCHED[0] = None
    _set_error("文心已启动，但 %.0f 秒内没有响应调试端口；请稍后重试。" % _START_WAIT)
    return False


async def _delegate_wenxin(task, timeout=180):
    ws_url = _wenxin_page()
    if not ws_url:
        raise RuntimeError("文心还没准备好")
    import websockets

    async with websockets.connect(ws_url, max_size=20 * 1024 * 1024) as ws:
        seq = [0]

        async def ev(expr):
            seq[0] += 1
            rid = seq[0]
            await ws.send(json.dumps({"id": rid, "method": "Runtime.evaluate", "params": {
                "expression": expr, "returnByValue": True, "awaitPromise": True}}))
            while True:
                msg = json.loads(await ws.recv())
                if msg.get("id") == rid:
                    r = msg.get("result", {}).get("result", {})
                    if r.get("subtype") == "error":
                        raise RuntimeError(r.get("description") or "页面脚本执行失败")
                    return r.get("value")

        # 1. 等页面把输入框加载出来，再把任务写进去
        put = "no-input"
        for _ in range(20):
            put = await ev(r"""(()=>{
              const n=document.querySelector('#chat-input-element');
              if(!n) return 'no-input';
              n.focus();
              n.innerHTML='';
              n.innerText=%s;
              n.dispatchEvent(new InputEvent('input',{bubbles:true,inputType:'insertText',data:%s}));
              return n.innerText.trim() ? 'ok' : 'empty';
            })()""" % (json.dumps(task), json.dumps(task)))
            if put == "ok":
                break
            await asyncio.sleep(0.5)
        if put != "ok":
            raise RuntimeError("文心输入框没写进去")
        await asyncio.sleep(0.5)

        # 2. 点发送
        sent = await ev(r"""(()=>{
          const b=document.querySelector('[class*="send-button"]');
          if(!b) return 'no-button';
          b.click(); return 'ok';
        })()""")
        if sent != "ok":
            raise RuntimeError("没找到文心发送按钮")

        # 3. 等最后一条回答稳定
        last = ""
        stable = 0
        deadline = time.time() + timeout
        while time.time() < deadline:
            await asyncio.sleep(2)
            cur = await ev(r"""(()=>{
              const bs=[...document.querySelectorAll('[class*="c-bubble"]')]
                .filter(e=>((typeof e.className==='string'?e.className:'')+'').includes('left-bubble'));
              if(!bs.length) return '';
              const b=bs[bs.length-1];
              const mds=[...b.querySelectorAll('[class*="md-content"]')]
                .filter(e=>(e.innerText||'').trim().length>0);
              const md=mds.length?mds[mds.length-1]:b;
              return md.innerText.trim();
            })()""") or ""
            if (cur and cur == last and len(cur) > 10
                    and not cur.endswith(("：", ":", "…"))
                    and "正在思考" not in cur):
                stable += 1
                if stable >= 3:
                    return cur
            else:
                stable = 0
                last = cur
        if last:
            return last
        raise RuntimeError("文心没有返回结果")


def delegate(task, timeout=180):
    """同步入口：把任务交给桌面 AI，返回它的回答文本。"""
    if not ensure_wenxin():
        raise RuntimeError(last_error() or "没找到可用的文心客户端")
    return asyncio.run(_delegate_wenxin(task, timeout=int(timeout)))
