# -*- coding: utf-8 -*-
"""台词库与本地回复：场景关键词、防复读、兜底话术与模型输出清洗。

从 main.py 拆出；DEFAULT_PERSONA、CFG 和记忆问答由 build(globals()) 注入。
"""
from __future__ import annotations

import re
import time


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v
PERSONA_CATS = [
    ("greet", "打招呼", "你好 / 在吗"),
    ("name", "自我介绍", "问你是谁"),
    ("tired", "累了", "累 / 困 / 烦"),
    ("eat", "吃饭", "饿 / 外卖 / 奶茶"),
    ("time", "问时间", "几点 / 星期"),
    ("joke", "玩笑", "无聊 / 讲笑话"),
    ("praise", "夸奖", "夸她 / 加油"),
    ("work", "工作学习", "写东西 / 作业"),
    ("bye", "告别", "拜拜 / 晚安"),
    ("fallback", "兜底", "没匹配上时"),
]


def persona_lines(cat):
    """某类台词库：用户在设置里改过的优先，否则用默认。"""
    val = CFG.get("persona") if isinstance(CFG.get("persona"), dict) else {}
    lines = val.get(cat)
    if isinstance(lines, list) and [s for s in lines if str(s).strip()]:
        return [str(s) for s in lines if str(s).strip()]
    return DEFAULT_PERSONA.get(cat, [""])


def persona_style_samples(per_cat=1):
    """把台词库压成几句“她平时这么说话”的样本，喂给本地小模型对齐口吻。"""
    cats = ("greet", "tired", "eat", "praise", "work", "joke", "bye", "fallback")
    out = []
    for cat in cats:
        lines = [s for s in persona_lines(cat) if s.strip()]
        out.extend(lines[:per_cat])
    return out[:8]


KEYWORDS = [
    (("你好", "hi", "hello", "在吗", "在不在", "早安", "早上好", "中午好",
       "下午好", "晚上好", "喂", "哈喽"), "greet"),
    (("名字", "你叫", "谁", "自我介绍"), "name"),
    (("累", "困", "烦", "难受", "加班", "崩", "压力", "焦虑", "emo", "失眠",
       "睡不着"), "tired"),
    (("吃", "饭", "饿", "外卖", "奶茶", "火锅", "咖啡", "水果", "零食"), "eat"),
    (("几点", "时间", "日期", "星期", "几号", "周几"), "time"),
    (("笑话", "段子", "玩", "无聊", "逗"), "joke"),
    (("加油", "夸", "厉害", "好看", "漂亮", "真棒", "可爱", "喜欢", "爱你",
       "抱抱", "贴贴"), "praise"),
    (("工作", "上班", "写", "代码", "作业", "学习", "paper", "项目", "考试",
       "复习", "论文", "bug"), "work"),
    (("再见", "拜拜", "晚安", "走了", "先走", "下线", "休息", "睡了"), "bye"),
]


SAID_RECENT = []          # [(ts, 句子)]，最近说出口的话，用来防复读


def mark_said(text):
    t = str(text or "").strip()
    if not t:
        return
    SAID_RECENT.append((time.time(), t))
    del SAID_RECENT[:-12]


def said_recent(n=8):
    return [t for _ts, t in SAID_RECENT[-int(n):]]


def line_said(text, ratio=0.72):
    """这句话最近是不是说过（近似也算）。"""
    import difflib
    t = str(text or "").strip()
    if not t:
        return True
    for old in said_recent(10):
        if old == t or difflib.SequenceMatcher(None, old, t).ratio() > ratio:
            return True
    return False


def pick_unsaid(cands, ratio=0.72, avoid=None):
    """候选句里挑一句最近没说过的；全说过就挑最不雷同的。"""
    import difflib
    cands = [str(c).strip() for c in (cands or []) if str(c).strip()]
    if not cands:
        return ""
    olds = said_recent(10) + [str(a).strip() for a in (avoid or []) if str(a).strip()]
    fresh = [c for c in cands if not any(
        o == c or difflib.SequenceMatcher(None, o, c).ratio() > ratio for o in olds)]
    if fresh:
        return fresh[0]
    def worst(c):
        return max([difflib.SequenceMatcher(None, o, c).ratio() for o in olds] or [0])
    return sorted(cands, key=worst)[0]


def repeated_fragment(text, n=3):
    """一句话内部有没有连续复读（同一 3 字片段出现两次以上/同字连打 3 次）。"""
    t = re.sub(r"[\s，。！？,.!?]", "", str(text or ""))
    if re.search(r"(.)\1{2,}", t):
        return True
    if len(t) < n * 2:
        return False
    seen = set()
    for i in range(len(t) - n + 1):
        frag = t[i:i + n]
        if frag in seen:
            return True
        seen.add(frag)
    return False


def local_reply(text):
    mem = memory_answer(text)
    if mem:
        return mem
    t = (text or "").lower()
    for keys, cat in KEYWORDS:
        if any(k in t for k in keys):
            return pick_unsaid(persona_lines(cat), ratio=0.62)
    hour = time.localtime().tm_hour
    if not t:
        return pick_unsaid(persona_lines("fallback"), ratio=0.62)
    if 6 <= hour < 11:
        tail = "早上好呀，今天想先做哪件事？"
    elif 11 <= hour < 14:
        tail = "中午了，吃饭了吗？"
    elif 14 <= hour < 19:
        tail = "下午容易犯困，起来伸个懒腰吧"
    elif 19 <= hour < 23:
        tail = "晚上啦，今天辛苦了"
    else:
        tail = "这么晚还没睡？陪你到写完为止"
    base = pick_unsaid(persona_lines("fallback"), ratio=0.62)
    tail = pick_unsaid([tail, "今天也要好好照顾自己呀", "有事就喊我，我在呢"], ratio=0.70)
    if len(t) <= 8:
        return base + "，" + tail
    return base + "。" + tail


def clean_local_reply(text, user_text=""):
    """本地小模型偶发自称模型/助手，统一洗一遍，洗不掉就回落到台词库。"""
    t = (text or "").strip()
    t = re.sub(r"<[^>]{0,24}>", "", t).replace("**", "").replace("```", "").strip()
    bad = ("AI", "人工智能", "语言模型", "大模型", "助手", "MiniCPM", "MNN",
           "Pocket", "0.3B", "面壁", "开源模型", "我无法")
    if (not t) or any(b in t for b in bad):
        u = user_text or ""
        if any(k in u for k in ("你是谁", "你叫", "名字", "自我介绍", "你是AI", "你是ai")):
            return "我是小羽呀，住在你桌面上的那个。"
        if any(k in u for k in ("吃", "饭", "饿")):
            return "我不用吃饭，看你吃得香我就开心。"
        return local_reply(user_text)
    # 小模型偶尔会“小羽小羽小羽”或整段打转，这种宁可换一句台词库
    if repeated_fragment(t) or line_said(t, 0.66):
        return local_reply(user_text)
    t = re.sub(r"^(作为|作为一个|作为一位)[^，。]{0,14}[，。]", "", t).strip()
    t = re.sub(r"[，,]\s*有什么(?:我)?可以帮.*?[？?]", "。", t).strip()
    if len(t) > 70:
        cut = max(t.rfind(p, 0, 70) for p in "。！？!?\n")
        t = t[:cut + 1] if cut >= 25 else t[:70].rstrip() + "…"
    return t



def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return (PERSONA_CATS, KEYWORDS, persona_lines, persona_style_samples,
            mark_said, said_recent, line_said,
            pick_unsaid, repeated_fragment, local_reply, clean_local_reply)
