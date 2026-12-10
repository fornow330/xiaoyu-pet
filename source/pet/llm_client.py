# -*- coding: utf-8 -*-
"""模型调用薄封装：云端单次问答、内置本地模型、是否需要云端。

从 main.py 拆出；CFG、云端 Key 校验、费用记账与日志由 build(globals()) 注入。
"""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request

CLOUD_READY_HINT = r"(打开|关掉|关闭|帮我|截图|搜索|音量|亮度|静音|播放|暂停|窗口|最小化|锁屏|关机|提醒|备忘|发消息|说说|QQ|微信|文件|复制|粘贴)"


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


def _norm_model(s):
    return re.sub(r"[^a-z0-9]", "", str(s or "").lower())


_MODEL_CATALOG_CACHE = {}
_MODEL_ALIAS_CACHE = {}
_MODEL_ALIAS_TTL = 6 * 3600


def _catalog_url(base):
    b = str(base or "").strip().rstrip("/")
    if b.endswith("/chat/completions"):
        b = b[: -len("/chat/completions")]
    return b + "/models"


def model_catalog(base, key, timeout=4, ttl=600):
    """拉接口的 /models 列表；失败返回空列表，不影响正常调用。

    这是聊天前的同步开销，超时压到 4 秒（原来 8 秒），网络差时不至于让第一句
    等太久；拉失败只缓存 60 秒，避免一次抖动就把模型名校正在十分钟内全关掉。
    """
    url = _catalog_url(base)
    now = time.time()
    hit = _MODEL_CATALOG_CACHE.get(url)
    if hit:
        keep = ttl if hit[1] else min(60, ttl)
        if now - hit[0] < keep:
            return hit[1]
    ids = []
    try:
        req = urllib.request.Request(url, headers={"Authorization": "Bearer " + str(key or ""),
                                                   "User-Agent": "XiaoyuPet-modelcheck"})
        with urllib.request.urlopen(req, timeout=int(timeout)) as r:
            data = json.loads(r.read().decode("utf-8", "ignore"))
        for item in (data.get("data") or []):
            mid = str((item or {}).get("id") or "").strip()
            if mid:
                ids.append(mid)
    except Exception as e:
        softlog.log_exception("llm.model_catalog", gap=60)
        ids = []
    _MODEL_CATALOG_CACHE[url] = (now, ids)
    return ids


def resolve_model_id(base, key, model):
    """把配置里的模型名对齐到接口真实的模型 id。

    常见情况：用户在别处复制了带版本后缀的名字（如 spark-x2.6-4B-12.31），
    接口只认 spark-x2.6-4b，于是每次都 HTTP 400。这里用 /models 列表做一次
    大小写/后缀无关的匹配，拉不到列表时按“去掉尾部版本号”兜底。
    """
    m = str(model or "").strip()
    if not m:
        return m
    # 同一个进程里核对过一次就不用再打网络：/models 是同步调用，冷启动聊天会白等
    alias_key = (_catalog_url(base), m)
    hit = _MODEL_ALIAS_CACHE.get(alias_key)
    if hit and time.time() - hit[0] < _MODEL_ALIAS_TTL:
        return hit[1]
    ids = model_catalog(base, key)
    fixed = m
    if ids:
        nm = _norm_model(m)
        low = {cid.lower(): cid for cid in ids}
        matched = None
        if m in ids:
            matched = m
        elif m.lower() in low:
            matched = low[m.lower()]
        else:
            for cid in ids:
                nc = _norm_model(cid)
                if nc and (nc == nm or nm.startswith(nc) or nc.startswith(nm)):
                    matched = cid
                    break
        if matched:
            fixed = matched
    if fixed == m:
        trimmed = re.sub(r"-\d+(?:\.\d+)+$", "", m)
        if trimmed and trimmed != m:
            low = {cid.lower(): cid for cid in ids}
            fixed = low.get(trimmed.lower(), trimmed)
    # 只有真的拿到 /models 列表才记住结果：拉失败时可能只是网络抖动，
    # 若把“没核对成功”也缓存 6 小时，模型名会一直错着、每句都吃 400。
    if ids:
        _MODEL_ALIAS_CACHE[alias_key] = (time.time(), fixed)
        while len(_MODEL_ALIAS_CACHE) > 64:
            _MODEL_ALIAS_CACHE.pop(next(iter(_MODEL_ALIAS_CACHE)))
    return fixed




def llm_once(system, user, max_tokens=400, timeout=45):
    """一次性问一句大模型，返回纯文本；失败抛异常。"""
    key = CFG.get("api_key") or ""
    if not key:
        raise RuntimeError("还没有配置云端 API Key：请在设置 → 模型里填自己的 Key，或改用本地模型")
    base = str(CFG.get("api_base") or "").strip().rstrip("/")
    if not base.startswith(("http://", "https://")):
        raise RuntimeError("API 地址没填对（要以 http:// 或 https:// 开头）")
    if not base.endswith("/chat/completions"):
        base = base + "/chat/completions"
    try:
        limit = max(1, int(max_tokens))
    except Exception:
        limit = 400
    model = str(CFG.get("api_model", "") or "")
    fixed = resolve_model_id(base, key, model)
    if fixed != model:
        CFG["api_model"] = fixed
        try:
            save_cfg(CFG)
        except Exception:
            softlog.log_exception("llm.save_fixed_model", gap=60)
        try:
            log_action("大模型", "校正 · 模型名", "%s → %s（接口只认这个 id）" % (model, fixed), "ok")
        except Exception:
            softlog.log_exception("llm.log_fixed_model", gap=60)
        model = fixed
    payload = {"model": model,
               "messages": [{"role": "system", "content": str(system)},
                            {"role": "user", "content": str(user)}],
               "temperature": 0.7, "max_tokens": limit,
               "stream": False}
    req_headers = {"Content-Type": "application/json",
                   "User-Agent": "XiaoyuPet/%s" % str(CFG.get("version") or "0.0.14"),
                   "Authorization": "Bearer " + key}

    def _post(extra=None, tokens=None):
        body = dict(payload)
        body["max_tokens"] = int(tokens or limit)
        if extra:
            body.update(extra)
        req = urllib.request.Request(
            base, data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers=req_headers)
        with urllib.request.urlopen(req, timeout=int(timeout)) as r:
            return json.loads(r.read().decode("utf-8", "ignore"))

    # 推理型模型（spark-x2.6-4b 这类）默认会把预算全烧在思维链上：实测
    # max_tokens 260/1200 全是 reasoning_tokens，正文 0 字。接口支持
    # enable_thinking=false 就一发直接出正文（实测 2 秒、113 tokens）；
    # 老接口不认这个字段时按 400/422 退回去，不影响别的服务商。
    think_off = {"enable_thinking": False}
    last_err = "接口没有返回内容"
    data = None
    for _try in range(2):
        tokens = limit if _try == 0 else min(2400, max(limit * 4, 1200))
        try:
            data = _post(think_off, tokens)
        except urllib.error.HTTPError as e:
            if think_off and e.code in (400, 422):
                think_off = None      # 这家不认这个开关，按原样再发
                data = _post(None, tokens)
            else:
                # 只留 "HTTPError" 太糊了：把状态码和服务端原文带给调用方/日志。
                try:
                    body = e.read().decode("utf-8", "ignore")[:160]
                except Exception:
                    body = ""
                raise RuntimeError("HTTP %s：%s" % (e.code, body or e.reason))
        if not isinstance(data, dict) or not isinstance(data.get("choices"), list) \
                or not data["choices"] or not isinstance(data["choices"][0], dict):
            err = data.get("error") if isinstance(data, dict) else None
            raise RuntimeError("接口没有返回可用回复：%s" % (str(err or "choices 为空")[:120]))
        choice = data["choices"][0]
        msg = choice.get("message") or {}
        text = str(msg.get("content") or "").strip()
        reasoning = (data.get("usage") or {}).get("completion_tokens_details") or {}
        # 正文为空且是 length 截断，多半预算又烧在思维链上，加预算再问一次。
        if text or choice.get("finish_reason") != "length" or not reasoning:
            if not text:
                last_err = "模型只输出了思考过程，没有正文"
                continue
            break
        last_err = "模型把 token 预算烧在思考上，没留正文"
    else:
        raise RuntimeError(last_err)
    try:
        usage = data.get("usage") or {}
        cost_record(usage.get("prompt_tokens") or 0,
                    usage.get("completion_tokens") or 0,
                    CFG.get("api_model", ""), False)
    except Exception:
        softlog.log_exception('main.llm_once@1986', gap=60)
        pass
    return text


def local_llm_once(system, user, max_tokens=120, timeout=90, temp=0.7):
    """问内置本地小模型一句；失败/空回复返回空串，调用方自己兜底。"""
    try:
        base = local_llm.ensure_local_model()
        payload = {"model": "MNN-Pocket-0.3B-Instruct-Q4_1",
                   "messages": [{"role": "system", "content": str(system)},
                                {"role": "user", "content": str(user)}],
                   "temperature": float(temp), "max_tokens": int(max_tokens), "stream": False}
        req = urllib.request.Request(
            base + "/chat/completions",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json",
                     "User-Agent": "XiaoyuPet-local", "Authorization": "Bearer local"})
        with urllib.request.urlopen(req, timeout=int(timeout)) as r:
            data = json.loads(r.read().decode("utf-8", "ignore"))
        return str(data["choices"][0]["message"].get("content") or "").strip()
    except Exception:
        return ""


def needs_cloud_text(text):
    """哪些话本地 0.3B 接不住，该交给云端大模型。"""
    t = str(text or "")
    if re.search(r"(你是谁|你叫什么|你的名字|介绍下你|介绍你自己)", t):
        return ""                      # 问她自己是谁，交给台词库/本地模型
    if re.search(CLOUD_READY_HINT, t):
        return "工具/桌面操作"
    if re.search(r"(为什么|分析|比较|计算|算一下|推一下|原理|区别|步骤|规划|计划|方案|策略|流程)", t):
        return "长链推理"
    if re.search(r"(是什么|是谁|多少|哪年|哪一年|几天|历史|新闻|介绍|解释|翻译|定义|概念)", t):
        return "事实性问答"
    if re.search(r"(写一份|写个|写篇|写段|写代码|文案|报告|邮件|作文|论文|提纲|大纲|润色|扩写|改写|总结一下)", t):
        return "长文写作"
    if len(t) > 80:
        return "长句复杂"
    return ""


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return llm_once, local_llm_once, needs_cloud_text

