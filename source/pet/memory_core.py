# -*- coding: utf-8 -*-
"""专属记忆库：读写记忆条目、检索、学习、备份整理。

从 main.py 拆出；CFG（记忆存在 config 的 memory 字段）与 DATA_DIR 由 build(globals()) 注入。
"""
from __future__ import annotations

import glob
import json
import os

import softlog


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v
def memory_bucket():
    mem = CFG.get("memory")
    if not isinstance(mem, dict):
        mem = {"name": "", "notes": []}
        CFG["memory"] = mem
    if not isinstance(mem.get("notes"), list):
        mem["notes"] = []
    return mem


def memory_notes():
    return [str(x) for x in memory_bucket().get("notes", []) if str(x).strip()]


def memory_conflicts(lines):
    """同一类别出现多个不同值就提示；返回 [(类别, [值...])]。"""
    values = {}
    for s in lines:
        for sep in ("：", ":"):
            if sep in s:
                k, v = s.split(sep, 1)
                k, v = k.strip(), v.strip()
                if k and v:
                    values.setdefault(k, [])
                    if v not in values[k]:
                        values[k].append(v)
                break
    return [(k, v) for k, v in values.items() if len(v) > 1]


def memory_summary_text():
    """把零散记忆压成一小段画像，不调用模型，开口就能说。"""
    mem = memory_bucket()
    name = str(mem.get("name") or "").strip()
    notes = memory_notes()
    buckets = {}
    for n in notes:
        for sep in ("：", ":"):
            if sep in n:
                k, v = n.split(sep, 1)
                k, v = k.strip(), v.strip()
                if k and v:
                    buckets.setdefault(k, [])
                    if v not in buckets[k]:
                        buckets[k].append(v)
                break
    parts = []
    if name:
        parts.append("你叫%s" % name)
    if buckets.get("项目"):
        parts.append("最近在做%s" % "、".join(buckets["项目"][-2:]))
    if buckets.get("喜欢"):
        parts.append("喜欢%s" % "、".join(buckets["喜欢"][-3:]))
    if buckets.get("不喜欢"):
        parts.append("不喜欢%s" % "、".join(buckets["不喜欢"][-2:]))
    if buckets.get("常用"):
        parts.append("常用%s" % "、".join(buckets["常用"][-3:]))
    if buckets.get("习惯"):
        parts.append("习惯%s" % "、".join(buckets["习惯"][-2:]))
    if not parts and notes:
        parts.append("；".join(notes[-4:]))
    if not parts:
        return "我还什么都没记住呢，你多跟我说说。"
    return "我记着：" + "；".join(parts) + "。"


def memory_answer(text):
    """本地聊天里最轻的一句“她记得”，不抢其他话术。"""
    t = (text or "").strip()
    name = str(memory_bucket().get("name") or "").strip()
    asks_sum = any(k in t for k in ("总结记忆", "总结一下记忆", "记忆总结",
                                    "你记得我什么", "整理一下记忆"))
    asks_name = any(k in t for k in ("我叫什么", "我的名字", "记得我", "还记得我"))
    asks_all = any(k in t for k in ("你记得", "记住了什么", "记得什么"))
    if asks_sum:
        return memory_summary_text()
    if asks_name and name:
        return "你叫%s呀，我记着呢。" % name
    if asks_all:
        notes = memory_notes()
        if notes:
            return memory_summary_text()
        return "现在还没记住什么，你多跟我说说。"
    return None


def memory_learn(text):
    """从一句话里认名字/项目/喜好，存本地；返回新记住的短句或 None。"""
    if not CFG.get("memory_on", True):
        return None
    t = (text or "").strip()
    if not t:
        return None
    import re
    mem = memory_bucket()
    rules = [
        (r"(?:我叫|我的名字是|叫我|以后叫我)([^\s，。,.!?！？、]{1,12})", "名字"),
        (r"(?:我在做|我在忙|我的项目是|项目叫)([^\s，。,.!?！？、]{1,24})", "项目"),
        (r"(?:我喜欢|我爱好)([^\s，。,.!?！？、]{1,20})", "喜欢"),
        (r"(?:我不喜欢|我讨厌)([^\s，。,.!?！？、]{1,20})", "不喜欢"),
        (r"(?:我常用|我经常用|我平常都用)([^\s，。,.!?！？、]{1,24})", "常用"),
        (r"(?:我一般|我习惯|我通常)([^\s，。,.!?！？、]{1,30})", "习惯"),
        (r"(?:我的作息是|我作息)([^\s，。,.!?！？、]{1,30})", "作息"),
        (r"(?:说话风格|回复风格)(?:是|：|:)?([^\s，。,.!?！？、]{1,20})", "说话风格"),
    ]
    for pat, kind in rules:
        m = re.search(pat, t)
        if not m:
            continue
        value = m.group(1).strip()[:80]
        if len(value) < 1:
            continue
        if kind == "名字":
            mem["name"] = value
            note = "名字：%s" % value
        else:
            note = "%s：%s" % (kind, value)
        notes = mem.get("notes") or []
        import difflib
        for i, old in enumerate(notes):
            oc, ov = _mem_split(old)
            if oc != kind:
                continue
            if ov == value:
                return None
            # 同一类里意思相近的合并：留更长、更具体的那条，别堆重复
            if difflib.SequenceMatcher(None, ov, value).ratio() > 0.8 or \
                    (ov and (ov in value or value in ov)):
                keep = value if len(value) >= len(ov) else ov
                merged = "%s：%s" % (kind, keep)
                if merged != old:
                    notes[i] = merged
                    mem["notes"] = notes[-20:]
                    save_cfg(CFG)
                    return merged
                return None
        if note in notes:
            return None
        notes.append(note)
        mem["notes"] = notes[-20:]
        save_cfg(CFG)
        return note
    return None


# ------------------------------------------- 记忆库：自动整理 + 按需检索
MEMORY_CATS = ("名字", "项目", "喜欢", "不喜欢", "常用", "习惯", "作息", "说话风格", "其他")


def _mem_split(line):
    """把“类别：内容”拆开；没有类别的归到“其他”，不丢原话。"""
    line = str(line or "").strip()
    for sep in ("：", ":"):
        if sep in line:
            k, v = line.split(sep, 1)
            k, v = k.strip(), v.strip()
            if k and v and len(k) <= 8:
                return k, v
    return "其他", line


def _mem_bigrams(text):
    s = re.sub(r"\s+", "", str(text or "")).lower()
    if len(s) < 2:
        return {s} if s else set()
    return {s[i:i + 2] for i in range(len(s) - 1)}


def memory_similar(a, b):
    ga, gb = _mem_bigrams(a), _mem_bigrams(b)
    if not ga or not gb:
        return 0.0
    return len(ga & gb) / float(len(ga | gb))


def memory_search(query, notes=None, limit=6):
    """按一句话检索记忆：字面重合 + 类别命中 + 整句包含，本地算、不调模型。"""
    notes = memory_notes() if notes is None else (
        [notes] if isinstance(notes, str) else [str(x) for x in notes])
    q = str(query or "").strip()
    if not q or not notes:
        return []
    qg = _mem_bigrams(q)
    scored = []
    for line in notes:
        cat, val = _mem_split(line)
        vg = _mem_bigrams(val)
        overlap = len(qg & vg) / float(max(1, len(qg)))
        score = overlap * 2.0
        if val and val in q:
            score += 1.4
        if cat and cat in q:
            score += 0.8
        if score >= 0.16:
            scored.append((score, line))
    scored.sort(key=lambda x: -x[0])
    return [line for _s, line in scored[:max(1, int(limit))]]


def memory_relevant(text, limit=6):
    """聊天时只带相关的几条：命中优先，没命中给名字 + 最近 3 条。"""
    notes = memory_notes()
    if not notes:
        return []
    pick = []
    name = str(memory_bucket().get("name") or "").strip()
    if name:
        pick.append("名字：%s" % name)
    for hit in memory_search(text, notes, max(1, limit - len(pick))):
        if hit not in pick:
            pick.append(hit)
    if len(pick) <= 1:
        for hit in notes[-3:]:
            if hit not in pick:
                pick.append(hit)
    return pick[:limit]


def memory_backup(notes=None):
    """整理前先备份，改坏了还能翻回去；保留最近 5 份。"""
    folder = os.path.join(DATA_DIR, "memory_backup")
    try:
        os.makedirs(folder, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        path = os.path.join(folder, "memory-%s.json" % stamp)
        data = list(notes) if notes is not None else memory_notes()
        # 同一秒内连续备份会互相覆盖，这里补一个序号
        n = 1
        while os.path.exists(path):
            path = os.path.join(folder, "memory-%s-%d.json" % (stamp, n))
            n += 1
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"time": stamp, "name": memory_bucket().get("name", ""),
                       "notes": data}, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
        files = sorted(glob.glob(os.path.join(folder, "memory-*.json")))
        for old in files[:-5]:
            try:
                os.remove(old)
            except Exception:
                softlog.log_exception('main.memory_backup@1750', gap=60)
                pass
        return path
    except Exception:
        return ""


def memory_organize(notes=None):
    """自动整理：统一“类别：内容”、去掉重复、同类相近合并；返回 (新列表, 统计)。"""
    src = list(memory_notes() if notes is None else notes)
    out = []
    merged = deduped = 0
    for raw in src:
        line = re.sub(r"\s+", " ", str(raw or "")).strip(" ，,。;；")
        if not line:
            continue
        cat, val = _mem_split(line)
        if cat not in MEMORY_CATS:
            cat = "其他"
        line2 = "%s：%s" % (cat, val)
        if line2 in out:
            deduped += 1
            continue
        found = None
        for i, existing in enumerate(out):
            ecat, eval_ = _mem_split(existing)
            contained = ((len(eval_) >= 3 and eval_ in val)
                         or (len(val) >= 3 and val in eval_))
            if ecat == cat and (contained or memory_similar(eval_, val) >= 0.66):
                found = i
                break
        if found is not None:
            old = _mem_split(out[found])[1]
            if len(val) > len(old):
                out[found] = line2
            merged += 1
            continue
        out.append(line2)
    return out, {"merged": merged, "deduped": deduped, "count": len(out),
                 "before": len([x for x in src if str(x).strip()])}

def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return (memory_bucket, memory_notes, memory_conflicts, memory_summary_text,
            memory_answer, memory_learn, _mem_split, _mem_bigrams, memory_similar,
            memory_search, memory_relevant, memory_backup, memory_organize, MEMORY_CATS)
