# -*- coding: utf-8 -*-
"""聊天助手线程：截屏读聊天、脱敏、判断意图并起草候选回复。

从 main.py 拆出；OCR、辅助模型与脱敏函数由 build(globals()) 注入。
"""
from __future__ import annotations

import json
import re
import urllib.error

from PyQt5.QtCore import QThread, pyqtSignal


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


class ChatAssistWorker(QThread):
    result_ready = pyqtSignal(dict)
    failed = pyqtSignal(str)
    state = pyqtSignal(str)

    def __init__(self, info, profile="", tone="", parent=None):
        super().__init__(parent)
        self.info = dict(info)
        self.profile = profile
        self.tone = tone

    def run(self):
        try:
            self.state.emit("正在读屏幕…")
            import time as _t
            _t.sleep(0.35)
            from PIL import ImageGrab
            # 前台是密码/UAC/锁屏时一张都不抓，和 presence 走同一道闸门
            try:
                import privacy_guard
                if privacy_guard.check()[0]:
                    self.failed.emit("现在前台是密码/登录界面，我不读屏幕")
                    return
            except Exception:
                _ = None
            bbox = self.info.get("bbox") or (0, 0, 0, 0)
            l, t, r, b = bbox
            # GetWindowRect 和 ImageGrab 都是系统物理像素，这一层可以放心直接裁。
            # 不要再拿 GetSystemMetrics 夹 bbox：本进程里它返回的是逻辑 DIP
            # （1536×960），而截图是 1920×1200，会把右侧/底部正常内容裁掉。
            l, t = max(0, l + 6), max(0, t + 40)
            r, b = max(l + 1, r - 6), max(t + 1, b - 6)
            if r - l < 200 or b - t < 160:
                self.failed.emit("窗口太小，先把聊天窗口拉大一点再读")
                return
            img = ImageGrab.grab(bbox=(l, t, r, b), all_screens=True)
            text = _chat_ocr(img)
            if not text.strip():
                self.failed.emit("没读到聊天文字：把聊天窗口切到前台、别最小化，再试一次")
                return
            self.state.emit("读到了 %d 行，正在判断意图…" % len(text.splitlines()))
            # 云端只看脱敏后的内容：手机号/证件号/银行卡/密钥不跟着截图文字上传。
            text_send = redact_sensitive(text)
            if text_send != text:
                self.state.emit("已抹掉手机号/证件号/银行卡等敏感信息，再发云端判断…")
            judge_sys = (
                "你是 Jev 的判断模型。只读聊天记录，先判断再谈回复。"
                "回答 7 个问题：对方想干什么、危险/紧张程度 1-9、对方真正需要什么、"
                "要不要马上回、最好怎么做、有没有坑、对方情绪温度。"
                "只输出一个 JSON，不要 markdown："
                '{"intent":"20字内","risk":1到9的整数,"need":"20字内",'
                '"urgency":"马上回/可以等等/先别回","action":"30字内","tension":1到9的整数,'
                '"trap":"有坑就写，没有就留空"}')
            judge_user = ("对方备注/关系：%s\n我的语气：%s\n"
                          "注意：忽略联系人列表、菜单、按钮、时间戳这些界面文字，只看对话内容。\n"
                          "聊天记录：\n%s" % (
                              self.profile or "未填",
                              self.tone or "自然、简短、像本人平时说话",
                              text_send[-1800:]))
            raw_judge = _assist_llm_text(judge_sys, judge_user, max_tokens=2000)
            judge = _parse_json_obj(raw_judge) or {}
            self.state.emit("判断完成，正在起草 3 条候选…")
            draft_sys = (
                "你是 Jev 的起草模型。根据判断小抄，写 3 条可以直接发出去的中文口语回复。"
                "顺序按合适程度从高到低；每条 15-45 字；像本人平时说话；"
                "不解释、不写括号动作、不加引号、不承诺转账或红包。"
                "只输出一个 JSON：{\"replies\":[\"第一条\",\"第二条\",\"第三条\"]}")
            judge_note = json.dumps({k: judge.get(k) for k in
                                     ("intent", "risk", "need", "urgency", "action", "trap")
                                     if judge.get(k)}, ensure_ascii=False)
            draft_user = ("对方备注/关系：%s\n我的语气：%s\n判断小抄：%s\n聊天记录：\n%s" % (
                self.profile or "未填", self.tone or "自然、简短、像本人平时说话",
                judge_note or "（判断失败，按稳妥方式回）", text_send[-1800:]))
            raw_draft = _assist_llm_text(draft_sys, draft_user, max_tokens=3500)
            reps = _parse_replies(raw_draft)
            if not reps:
                self.failed.emit("模型这次没给出可用的候选，再点一次试试")
                return
            self.state.emit("判断和起草完成")
            self.result_ready.emit({
                "intent": str(judge.get("intent") or "").strip(),
                "risk": _to_int(judge.get("risk")),
                "advice": str(judge.get("action") or "").strip(),
                "need": str(judge.get("need") or "").strip(),
                "urgency": str(judge.get("urgency") or "").strip(),
                "replies": reps[:3], "ocr": text})
        except urllib.error.HTTPError as e:
            try:
                body = e.read().decode("utf-8", "ignore")[:120]
            except Exception:
                body = ""
            self.failed.emit("接口返回 %s %s" % (e.code, body))
        except Exception as e:
            self.failed.emit(type(e).__name__ + ": " + str(e)[:120])


def _to_int(v, default=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        import re
        m = re.search(r"\d+", str(v or ""))
        return int(m.group()) if m else default


def _parse_json_obj(raw):
    """从模型回复里抠出第一个 JSON 对象，容忍 ``` 包裹和前后废话。"""
    import re
    s = str(raw or "").strip()
    s = re.sub(r"^```[a-zA-Z]*", "", s).strip()
    s = re.sub(r"```$", "", s).strip()
    try:
        i, j = s.find("{"), s.rfind("}")
        if i >= 0 and j > i:
            d = json.loads(s[i:j + 1])
            return d if isinstance(d, dict) else None
    except Exception:
        softlog.log_exception('main._parse_json_obj@6445', gap=60)
        pass
    return None


def _parse_replies(raw):
    """起草结果只认 replies；模型跑偏时用引号里的话兜底。"""
    import re
    d = _parse_json_obj(raw) or {}
    reps = [str(x).strip().strip('"') for x in (d.get("replies") or []) if str(x).strip()]
    if reps:
        return reps[:3]
    quotes = re.findall(r"“([^”]{4,60})”|\"([^\"]{4,60})\"", str(raw or ""))
    reps = [a or b for a, b in quotes if (a or b)]
    return reps[:3] if len(reps) >= 2 else []



def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return ChatAssistWorker, _to_int, _parse_json_obj, _parse_replies
