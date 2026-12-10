# -*- coding: utf-8 -*-
"""万能链接解析：短链展开、站点识别、标题摘要抓取与展示文本。

从 main.py 拆出；只依赖标准库，可单独测试。
"""
from __future__ import annotations

import html as _html
import re
import urllib.parse
import urllib.request


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v

# ------------------------------------------------- 万能链接解析
LINK_RE = re.compile(r"https?://[^\s<>\"'）】，。；]+")
HTTP_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
           "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")
SITE_NAMES = {
    "v.douyin.com": "抖音", "douyin.com": "抖音", "iesdouyin.com": "抖音",
    "b23.tv": "B站", "bilibili.com": "B站", "bilibili.tv": "B站",
    "mp.weixin.qq.com": "公众号", "xhslink.com": "小红书", "xiaohongshu.com": "小红书",
    "weibo.com": "微博", "weibo.cn": "微博", "zhihu.com": "知乎",
    "youtube.com": "YouTube", "youtu.be": "YouTube", "github.com": "GitHub",
    "t.cn": "微博", "kuaishou.com": "快手", "v.kuaishou.com": "快手",
}


def find_link(text):
    m = LINK_RE.search(str(text or ""))
    if not m:
        return ""
    return m.group(0).rstrip("，。；、)】\"'")


def share_hint(text):
    """从“复制打开抖音，看看【谁的作品】文案 https://…”里剥出人写的文案。"""
    url = find_link(text)
    if not url:
        return ""
    hint = str(text).replace(url, " ")
    for junk in ("复制打开抖音", "长按复制此条消息", "打开抖音搜索", "直接观看视频",
                 "看看", "的作品", "复制此链接", "打开抖音"):
        hint = hint.replace(junk, " ")
    hint = re.sub(r"[【】\[\]（）()]", " ", hint)
    hint = re.sub(r"\s+\d{1,2}/\d{1,2}\s*[:\d]{0,4}\s*(?:am|pm)?\s*[^\u4e00-\u9fff]*$",
                  " ", hint, flags=re.I)
    hint = re.sub(r"\s+", " ", hint).strip(" ，,。.…:：-·|")
    return hint[:200]


def url_host(url):
    try:
        return (urllib.parse.urlsplit(url).netloc or "").lower()
    except Exception:
        return ""


def url_site(url):
    host = url_host(url)
    # 只按"完整域名或子域"匹配：以前用 `key in host` 子串匹配，
    # 会把 notdouyin.com、fakezhihu.com.cn 这类钓鱼域名当成抖音/知乎。
    for key in sorted(SITE_NAMES, key=len, reverse=True):
        if host == key or host.endswith("." + key):
            return SITE_NAMES[key]
    return host or "网页"


def _meta_tags(body):
    """把 <meta> 的属性和 <title> 拆出来，兼容 content 在前/在后两种写法。"""
    tags = {}
    for tag in re.findall(r"<meta\b[^>]*>", body, re.I | re.S)[:60]:
        attrs = {}
        for k, v1, v2 in re.findall(
                r'([\w:.-]+)\s*=\s*(?:"([^"]*)"|\'([^\']*)\')', tag):
            attrs[k.lower()] = (v1 or v2).strip()
        key = (attrs.get("property") or attrs.get("name") or "").lower()
        content = attrs.get("content") or ""
        if key and content:
            tags.setdefault(key, content)
    title = ""
    m = re.search(r"<title[^>]*>(.*?)</title>", body, re.I | re.S)
    if m:
        title = re.sub(r"\s+", " ", m.group(1)).strip()
    return tags, title


def _clean_text(s, limit=300):
    s = re.sub(r"<[^>]+>", "", str(s or ""))
    s = _html.unescape(s)
    s = re.sub(r"\s+", " ", s).strip()
    return s[:limit]


def parse_link(url, hint=""):
    """解析一条链接：短链展开 + 抓标题/摘要。页面不给标题时用分享文案补，绝不编造。"""
    url = str(url or "").strip()
    if not url:
        return {"ok": False, "url": url, "err": "没有链接"}
    if not url.lower().startswith(("http://", "https://")):
        url = "https://" + url
    hint = _clean_text(hint, 200)
    result = {"ok": False, "url": url, "final": url, "site": url_site(url),
              "title": "", "desc": "", "err": "", "from_hint": False}
    req = urllib.request.Request(url, headers={
        "User-Agent": HTTP_UA,
        "Accept-Language": "zh-CN,zh;q=0.9",
        "Accept": "text/html,application/xhtml+xml",
    })
    # 抖音/小红书分享页不向未登录请求给标题，又慢：带了分享文案就只展开短链
    quick = bool(hint) and result["site"] in ("抖音", "小红书", "快手")
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            final = r.geturl()
            raw = r.read(1024 if quick else 600000)
            charset = r.headers.get_content_charset() or "utf-8"
        body = raw.decode(charset, "ignore")
    except Exception as e:
        result["err"] = type(e).__name__ + ": " + str(e)[:80]
        return result
    result["final"] = final
    result["site"] = url_site(final)
    if quick:
        result["title"] = hint
        result["from_hint"] = True
        result["ok"] = True
        return result
    tags, title = _meta_tags(body)
    result["title"] = _clean_text(tags.get("og:title") or tags.get("twitter:title")
                                  or title, 120)
    result["desc"] = _clean_text(tags.get("og:description") or tags.get("description")
                                 or tags.get("twitter:description"), 300)
    # 抖音分享页把文案放在 JSON 的 desc 字段里，标题经常是空的
    if not result["desc"] or not result["title"]:
        m = re.search(r'"desc"\s*:\s*"([^"]{4,200})"', body)
        if m:
            result["desc"] = result["desc"] or _clean_text(m.group(1), 300)
    if not result["title"]:
        m = re.search(r'"title"\s*:\s*"([^"]{2,120})"', body)
        if m:
            result["title"] = _clean_text(m.group(1), 120)
    result["ok"] = bool(result["title"] or result["desc"])
    if not result["ok"] and hint:
        # 抖音/小红书这类分享页不向未登录请求给 title，用一起贴来的文案补
        result["title"] = hint
        result["from_hint"] = True
        result["ok"] = True
    if not result["ok"]:
        m = re.search(r"/video/(\d{6,})", final)
        if m and result["site"] == "抖音":
            result["title"] = "抖音视频（ID %s）" % m.group(1)
            result["err"] = "抖音不给未登录页面标题；把分享文案一起贴上，就能显示视频文案"
        else:
            result["err"] = "页面没给标题/摘要（可能需要登录）"
    return result


def link_text(res):
    if not res:
        return "没解析出内容"
    if not res.get("ok"):
        return "解析失败：%s\n链接：%s" % (res.get("err") or "未知原因", res.get("url"))
    first = ("分享文案：%s" % res.get("title")) if res.get("from_hint") \
        else ("标题：%s" % (res.get("title") or "（无）"))
    lines = ["站点：%s" % res.get("site", ""), first]
    if res.get("desc"):
        lines.append("摘要：%s" % res["desc"])
    if res.get("from_hint"):
        lines.append("（页面不给未登录标题，上面是你贴的分享文案）")
    lines.append("链接：%s" % (res.get("final") or res.get("url")))
    return "\n".join(lines)




def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return find_link, share_hint, url_host, url_site, parse_link, link_text
