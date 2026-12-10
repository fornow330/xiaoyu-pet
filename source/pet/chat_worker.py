# -*- coding: utf-8 -*-
"""聊天主线程：云端/本地分流、人格提示词、工具调用回传与失败回退。

从 main.py 拆出；配置、模型、人格与日志函数由 build(globals()) 注入。
"""
from __future__ import annotations

import json
import random
import threading
import time
import urllib.error
import urllib.request

from PyQt5.QtCore import QThread, pyqtSignal


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


class ChatWorker(QThread):
    done = pyqtSignal(str)
    failed = pyqtSignal(str)
    state = pyqtSignal(str)
    tool_requested = pyqtSignal(str, str, str)  # call_id, name, arguments_json

    def __init__(self, cfg, text, history, trace=""):
        super().__init__()
        self.cfg = dict(cfg)
        self.text = text
        self.history = history
        self.trace = trace
        self._tool_event = threading.Event()
        self._tool_result = ""
        self._tool_call_id = ""
        self._stop = False
        self._response = None

    def request_stop(self):
        self._stop = True
        self._tool_event.set()
        # 停止按钮发出后，尽量把还在等 HTTP 响应的连接也断掉，别等 45 秒超时
        resp = self._response
        if resp is not None:
            try:
                resp.close()
            except Exception:
                softlog.log_exception('main.ChatWorker.request_stop@3791', gap=60)
                pass

    def deliver_tool_result(self, call_id, result):
        # 超时后迟到的结果不能塞给下一个工具调用：只认当前等待的那一次。
        want = getattr(self, "_tool_call_id", "")
        if call_id and want and str(call_id) != str(want):
            return
        self._tool_result = str(result)
        self._tool_event.set()

    def _persona_line(self, cat):
        """台词库可能被用户清空；空列表时返回空串，别让 [0] 把整轮对话打断。"""
        try:
            lines = [str(s).strip() for s in persona_lines(cat) if str(s).strip()]
        except Exception:
            lines = []
        return lines[0] if lines else ""

    def _persona_fallback(self):
        """本地模型超时/报错时，别把错误直接甩给用户，先用她自己的话接住。"""
        said = said_recent(6)
        for cat in ("fallback", "tired", "greet", "care"):
            try:
                lines = [s.strip() for s in persona_lines(cat) if str(s).strip()]
            except Exception:
                lines = []
            for line in lines:
                if line not in said:
                    return line
        return "我这会儿有点卡住，先陪你缓一缓，等下再跟我说一遍好不好？"

    def _http(self, base, key, payload, timeout):
        """发一次请求，返回 (data, 耗时秒)。停止时抛异常交给上层收尾。"""
        def _send(body):
            req = urllib.request.Request(
                base, data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                headers={"Content-Type": "application/json",
                         "Authorization": "Bearer " + key})
            t_req = time.monotonic()
            with urllib.request.urlopen(req, timeout=timeout) as r:
                self._response = r
                try:
                    data = json.loads(r.read().decode("utf-8", "ignore"))
                finally:
                    self._response = None
            return data, time.monotonic() - t_req

        try:
            return _send(payload)
        except urllib.error.HTTPError as e:
            # 老接口不认 enable_thinking，400/422 就按原样再发一次。
            if e.code in (400, 422) and "enable_thinking" in payload:
                body = dict(payload)
                body.pop("enable_thinking", None)
                return _send(body)
            raise

    def run(self):
        set_flow(self.trace or begin_flow("chat", 180), 180)
        try:
            local = bool(self.cfg.get("_local_model"))
            if local:
                if not local_llm.can_run_local():
                    self.failed.emit("本地模型还没下载，请在设置里选择“本地 MNN-Pocket-0.3B”并同意下载。")
                    return
                base = local_llm.ensure_local_model(progress=self.state.emit)
                key = "local"
                model = "MNN-Pocket-0.3B-Instruct-Q4_1"
                timeout = 60
            else:
                base = (self.cfg.get("api_base") or "").rstrip("/")
                key = self.cfg.get("api_key") or ""
                model = self.cfg.get("api_model", "")
                timeout = 45
                if not key:
                    self.failed.emit("还没有配置云端 API Key，改用本地小模型")
                    return
                fixed = resolve_model_id(base, key, model)
                if fixed != model:
                    old_model = model
                    model = fixed
                    self.cfg["api_model"] = fixed
                    try:
                        CFG["api_model"] = fixed
                        save_cfg(CFG)
                    except Exception:
                        softlog.log_exception("chat.fix_model", gap=60)
                    try:
                        log_action("大模型", "校正 · 模型名",
                                   "%s → %s（接口只认这个 id）" % (old_model, fixed), "ok")
                    except Exception:
                        softlog.log_exception("chat.log_fix_model", gap=60)
            if not base.endswith("/chat/completions"):
                base = base + "/chat/completions"
            if not base.startswith(("http://", "https://")):
                self.failed.emit("接口地址不对（要以 http:// 或 https:// 开头），去设置里检查一下 API 地址吧。")
                return
            if local:
                samples = persona_style_samples()
                sys_prompt = ("你就是小羽，一个住在用户电脑桌面上的小天使女孩："
                              "浅栗色长发、背后有白羽翼、总是抱着奶油色兔子玩偶。"
                              "你不是 AI、不是模型、不是助手，不要提模型、参数、训练、开源。"
                              "只回一句口语化的话，40字以内，甜美可爱，偶尔提到翅膀或兔子。")
                if samples:
                    sys_prompt += "你平时就是这么说话的：" + "；".join(samples) + "。"
                mem_top = self.cfg.get("_memory") or []
                if mem_top:
                    sys_prompt += "你记得：" + "；".join(mem_top[-3:]) + "。"
                said = said_recent(6)
                if said:
                    sys_prompt += "最近已经说过（这次务必换个说法）：" + "；".join(said) + "。"
                sys_prompt += "不要解释、不要列清单、不要反问太多；像陪在旁边的女孩随口接话。"
            else:
                sys_prompt = ("你是桌面宠物小羽，一个住在用户电脑桌面上的小天使女孩："
                              "浅栗色长发、背后有白羽翼、总是抱着奶油色兔子玩偶。"
                              "说话简短（不超过40字）、口语化、语气甜美可爱，"
                              "偶尔提到翅膀或兔子。不要说自己是 AI 或助手，不要长篇大论。")
                if self.cfg.get("ai_tools", True):
                    sys_prompt += ("你可以调用工具箱帮用户做桌面操作：打开白名单应用/文件夹、"
                                   "打开网址、搜索、截图/保存截图、读写剪贴板、查系统状态、"
                                   "调音量、控制音乐播放、显示桌面/最小化全部窗口、列出窗口/切换窗口/调整窗口布局、"
                                   "开关专注计时、定时提醒（可查看/取消）、打开 Windows 设置页、"
                                   "切换深浅色主题、关显示器、本地备忘（记/看/删）、"
                                   "保持屏幕唤醒、调亮度、打开小羽窗口、让她睡觉/叫醒/动一动、锁屏、"
                                   "给 QQ 好友或群发消息、发 QQ 空间说说。"
                                   "只有用户确实要你动手时才调用工具；普通闲聊不要调用。"
                                   "发消息/发说说必须用用户原话里的联系人和内容，不确定先问，绝不自己编收件人或改写内容。"
                                   "工具返回后，用一句小羽口吻告诉用户结果，不要念工具名、参数或内部路径。"
                                   "每台电脑能力不同：麦克风、亮度、外接屏、系统设置页可能不可用；"
                                   "失败就如实说明，不要假装成功。"
                                   "删除文件、付款、安装、上传、改文件这些不要调用工具；"
                                   "如果用户要做，直接说这事得他手动确认。")
            mem = self.cfg.get("_memory") or []
            if mem:
                sys_prompt += "你记得关于用户的事：" + "；".join(mem[-6:]) + "。聊天时自然带出，不要一次全说。"
            per = self.cfg.get("_persona") or {}
            base_lines = per.get("fallback") or per.get("greet") or []
            if base_lines:
                sys_prompt += "你的性格底色：" + "；".join(base_lines[:2]) + "。"
            else:
                sys_prompt += "你有自己的小性格：被夸会害羞，被冷落会小声嘟囔，关心人时嘴硬心软。"
            diary = str(self.cfg.get("_diary") or "")
            if diary:
                sys_prompt += "你最近几天的日记（自然带出，别一次全说）：" + diary + "。"
            msgs = [{"role": "system", "content": sys_prompt}]
            history = trim_current_from_history(self.history, self.text)
            if local:
                # 小模型光靠系统提示容易跑偏，用几组台词样本当例子锚住口吻
                for _u, _cat in (("你好呀", "greet"), ("今天好累", "tired"), ("我饿了", "eat")):
                    _a = self._persona_line(_cat)
                    if not _a:
                        continue          # 用户把这条话术清空了，就别塞个空 assistant
                    msgs.append({"role": "user", "content": _u})
                    msgs.append({"role": "assistant", "content": _a})
                msgs.extend(history[-6:])
            else:
                msgs.extend(history[-12:])
            msgs.append({"role": "user", "content": self.text})
            endpoint = base.split("//")[-1][:100]
            log_action("大模型", "请求 · 发出请求",
                       "模式=%s · 模型=%s · 接口=%s · 历史=%d条 · 用户消息=“%s”" % (
                           "本地" if local else "云端", model, endpoint,
                           len(history), self.text[:120]), "ok")

            use_tools = (not local) and bool(self.cfg.get("ai_tools", True))
            for _round in range(3):
                if self._stop:
                    return
                payload = {"model": model,
                           "messages": msgs,
                           "temperature": 0.92 if local else 0.85,
                           "max_tokens": 120 if local else 900}
                if use_tools:
                    payload["tools"] = AI_TOOLS
                    payload["tool_choice"] = "auto"
                if not local:
                    # 推理型模型的思考链会把预算吃光，正文/工具调用都出不来；
                    # 关掉思考后实测 2 秒出结果。不认这字段的接口由 _http 退回。
                    payload["enable_thinking"] = False
                data, cost = self._http(base, key, payload, timeout)
                if self._stop:
                    return
                # 推理型模型会把预算烧在思维链上：正文空、finish_reason=length。
                # 这种情况加预算重问一次，别把空气泡发给用户。
                _choice = (data.get("choices") or [{}])[0] if isinstance(data, dict) else {}
                _msg = _choice.get("message") or {}
                if _choice.get("finish_reason") == "length" and not _msg.get("tool_calls") \
                        and not str(_msg.get("content") or "").strip():
                    payload["max_tokens"] = 1600
                    log_action("大模型", "重问 · 只出思考没正文",
                               "模型=%s · 预算加到 1600 再问一次" % model, "ok")
                    data, cost = self._http(base, key, payload, timeout)
                    if self._stop:
                        return
                if not isinstance(data, dict):
                    self.failed.emit("接口返回的不是 JSON 对象，检查一下 API 地址是不是填错了。")
                    return
                if data.get("error"):
                    err = data.get("error")
                    if isinstance(err, dict):
                        err = err.get("message") or err.get("code") or err
                    self.failed.emit("接口报错：%s" % str(err)[:160])
                    return
                choices = data.get("choices")
                if not isinstance(choices, list) or not choices \
                        or not isinstance(choices[0], dict) \
                        or not isinstance(choices[0].get("message"), dict):
                    self.failed.emit("接口没有返回可用回复（choices 为空），稍后再试。")
                    return
                msg = choices[0]["message"]
                calls = msg.get("tool_calls") or []
                usage = data.get("usage") or {}
                usage_txt = ""
                if usage.get("prompt_tokens") is not None or usage.get("completion_tokens") is not None:
                    usage_txt = " · tokens=%s→%s" % (
                        usage.get("prompt_tokens", "?"), usage.get("completion_tokens", "?"))
                try:
                    cost_record(usage.get("prompt_tokens") or 0,
                                usage.get("completion_tokens") or 0, model, local)
                except Exception:
                    softlog.log_exception('main.ChatWorker.run@3934', gap=60)
                    pass
                if not calls:
                    content = (msg.get("content") or "").strip()
                    raw_content = content
                    if local:
                        content = clean_local_reply(content, self.text)
                    if not content:
                        # 推理型模型偶发“只思考不说话”，别给她发一个空气泡
                        reply = self._persona_fallback()
                        log_action("大模型", "回退 · 预置台词",
                                   "模型没给正文 · “%s”" % reply[:80], "ok")
                        if self._stop:
                            return
                        self.done.emit(reply)
                        return
                    log_action("大模型", "回复 · 收到回复",
                               "轮次=%d · 耗时 %.2fs · 回复 %d 字 · 工具调用=0%s · 内容=“%s”%s" % (
                                   _round + 1, cost, len(content), usage_txt, content[:500],
                                   (" · 原文=“%s”" % raw_content[:120]) if raw_content != content else ""),
                               "ok")
                    if self._stop:
                        return
                    self.done.emit(content)
                    return
                log_action("大模型", "回复 · 收到工具请求",
                           "轮次=%d · 耗时 %.2fs%s · 工具=%s · 参数=%s" % (
                               _round + 1, cost, usage_txt,
                               ", ".join((tc.get("function") or {}).get("name", "") for tc in calls),
                               " | ".join(str((tc.get("function") or {}).get("arguments") or "")[:200]
                                          for tc in calls)), "ok")
                msgs.append({"role": "assistant",
                             "content": msg.get("content") or "",
                             "tool_calls": calls})
                for tc in calls:
                    fn = tc.get("function") or {}
                    name = fn.get("name") or ""
                    raw_args = fn.get("arguments") or "{}"
                    try:
                        args = json.loads(raw_args) if isinstance(raw_args, str) else (raw_args or {})
                    except Exception:
                        args = {}
                    call_id = tc.get("id") or ("call_%d" % random.randint(1, 999999))
                    self._tool_result = ""
                    self._tool_call_id = call_id
                    self._tool_event.clear()
                    self.tool_requested.emit(call_id, name, json.dumps(args, ensure_ascii=False))
                    if self._tool_event.wait(60):
                        result = self._tool_result
                    else:
                        result = "工具执行超时，先告诉用户这次没完成。"
                    if self._stop:
                        return
                    log_action("大模型", "执行 · 工具结果回传",
                               "%s · %d 字 · %s" % (
                                   name, len(str(result)),
                                   "超时" if not self._tool_event.is_set() else "已返回"),
                               "ok" if self._tool_event.is_set() else "failed")
                    msgs.append({"role": "tool", "tool_call_id": call_id,
                                 "content": result[:2000]})
            self.failed.emit("工具调用次数过多，先停一下")
        except urllib.error.HTTPError as e:
            if self._stop:
                return
            try:
                body = e.read().decode("utf-8", "ignore")[:160]
            except Exception:
                body = ""
            log_action("大模型", "接口返回错误", "HTTP %s · %s" % (e.code, body[:160]), "failed")
            if self._stop:
                return
            if bool(self.cfg.get("_local_model")):
                reply = self._persona_fallback()
                log_action("大模型", "回退 · 预置台词",
                           "HTTP %s 后回退 · “%s”" % (e.code, reply[:80]), "ok")
                self.done.emit(reply)
                return
            self.failed.emit("接口返回 %s %s" % (e.code, body))
        except Exception as e:
            # 用户点“停止”时 close 掉连接会让 read 抛异常，这不是请求失败，
            # 别再往聊天窗里塞一条红色错误。
            if self._stop:
                return
            log_action("大模型", "请求失败", type(e).__name__ + ": " + str(e)[:160], "failed")
            if bool(self.cfg.get("_local_model")):
                reply = self._persona_fallback()
                log_action("大模型", "回退 · 预置台词",
                           type(e).__name__ + " 后回退 · “%s”" % reply[:80], "ok")
                self.done.emit(reply)
                return
            self.failed.emit(type(e).__name__ + ": " + str(e)[:120])


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return ChatWorker
