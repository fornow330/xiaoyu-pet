# -*- coding: utf-8 -*-
"""小羽的生活片段库（程序化微动作，不新增立绘）。

130 个生活片段：工作/休息/闲时各 20 个变体，其余日常各 10 个；每个片段只给出现有姿态、
一个小道具和一句话，具体道具的呼吸/摇摆/蒸汽由 PetWindow.life_draw 画。
"""
import datetime
import json
import random
import socket
import urllib.request

CITY_FALLBACK = "武汉"

REGION_CITY = {
    "hubei": "武汉", "湖北省": "武汉", "湖北": "武汉",
    "sichuan": "成都", "四川省": "成都", "四川": "成都",
    "guangdong": "广州", "广东省": "广州", "广东": "广州",
    "shanghai": "上海", "上海市": "上海", "上海": "上海",
    "beijing": "北京", "北京市": "北京", "北京": "北京",
    "shaanxi": "西安", "陕西省": "西安", "陕西": "西安",
    "hunan": "长沙", "湖南省": "长沙", "湖南": "长沙",
    "chongqing": "重庆", "重庆市": "重庆", "重庆": "重庆",
    "zhejiang": "杭州", "浙江省": "杭州", "浙江": "杭州",
    "jiangsu": "南京", "江苏省": "南京", "江苏": "南京",
}

# 地域口吻：只改早饭、傍晚散步这两类，不硬套方言。
LOCALE = {
    "武汉": {"breakfast": "热干面要加辣吗？", "walk": "江滩的风现在应该很舒服。"},
    "成都": {"breakfast": "来碗红油抄手？", "walk": "府南河边适合慢慢走。"},
    "广州": {"breakfast": "早茶要不要来一笼虾饺？", "walk": "珠江边晚风刚刚好。"},
    "上海": {"breakfast": "生煎配豆浆，好不好？", "walk": "黄浦江边现在亮灯了。"},
    "北京": {"breakfast": "豆汁儿还是豆腐脑？", "walk": "胡同里遛一圈吧。"},
    "西安": {"breakfast": "肉夹馍要不要加青椒？", "walk": "城墙根下走一走。"},
    "长沙": {"breakfast": "嗦碗米粉，加个蛋？", "walk": "湘江边风大，披件外套。"},
    "重庆": {"breakfast": "小面二两，少辣？", "walk": "江边台阶多，慢点走。"},
    "杭州": {"breakfast": "片儿川还是小笼？", "walk": "西湖边现在人少。"},
    "南京": {"breakfast": "鸭血粉丝汤？", "walk": "秦淮河边走慢一点。"},
}

_GROUPS = [
    ("wake", "起床", (((6, 0), (9, 30)),), ("pose_tiptoe", "pose_shift", "wave"),
     ("sun", "clock", "curtain", "phone", "mug"), (
        "早呀，天亮啦。", "再躺五分钟…就五分钟。", "今天也慢慢来。",
        "窗帘缝里有光。", "先伸个懒腰。", "拖鞋跑哪去了？",
        "眼睛还没睁开…", "先看看几点了。", "被窝里好暖。",
        "醒了，但还没完全醒。")),
    ("wash", "洗漱", (((6, 20), (9, 10)),), ("pose_shift", "pose_tiptoe"),
     ("toothbrush", "water", "mirror", "towel", "soap"), (
        "去洗脸啦。", "牙刷在杯子里。", "水温刚好。", "镜子里头发翘了。",
        "洗把脸清醒一下。", "毛巾挂哪儿了？", "刷牙要认真。",
        "水别开太大。", "洗完脸好清爽。", "耳朵后面也要洗。")),
    ("breakfast", "早饭", (((6, 30), (9, 40)),), ("happy", "idle"),
     ("noodle", "bowl", "soy", "bun", "egg"), (
        "早饭吃什么？", "豆浆还是牛奶？", "包子刚出锅。", "先喝口热水。",
        "早饭别站着吃。", "油条好香。", "鸡蛋煮好了。", "慢慢嚼。",
        "记得吃早饭。", "今天想吃点热的。")),
    ("work", "工作", (((9, 0), (11, 40)), ((14, 0), (17, 40))), ("pose_shift", "pose_tiptoe", "idle"),
     ("paper", "ruler", "pencil", "laptop", "chart"), (
        "图纸摊开啦。", "先看这一页。", "这段要核对。", "键盘敲得真快。",
        "我帮你看着进度。", "线条别画歪。", "表格对齐了。", "数据再算一遍。",
        "先做五分钟。", "这页快看完了。", "这一页先标个记号。", "别急着一次做完。",
        "先理清顺序再动手。", "核对完再往下翻。", "表格别漏了单位。",
        "先保存一下再改。", "做不完明天接着来。", "歇口气再看下一段。",
        "这一行慢慢对。", "翻页前先看一眼页码。")),
    ("rest", "休息", (((10, 0), (11, 30)), ((15, 0), (17, 20))), ("wave", "happy", "pose_shift"),
     ("water", "mug", "window", "fan", "eye"), (
        "起来走两步。", "肩膀耸一耸。", "喝口水吧。", "看看远处。",
        "眼睛歇一会儿。", "伸个懒腰。", "脖子转一转。", "手别一直悬着。",
        "坐太久啦。", "休息五分钟。", "手腕也转一转。", "靠背往后一点。",
        "把腿伸直。", "去倒杯水。", "闭眼数到二十。", "深呼吸三次。",
        "肩膀放松，别端着。", "站起来晃一晃。", "离开屏幕一小会儿。",
        "给自己揉揉太阳穴。")),
    ("noon", "午饭", (((11, 30), (13, 40)),), ("happy", "idle"),
     ("bowl", "rice", "soup", "phone", "pillow"), (
        "午饭时间。", "今天吃什么？", "别又拖到下午。", "饭吃了吗？",
        "外卖到哪儿了？", "先吃再忙。", "喝口汤。", "午睡十分钟。",
        "下午再战。", "吃饱了才有力气。")),
    ("evening", "傍晚", (((17, 0), (19, 40)),), ("idle", "pose_tiptoe", "wave"),
     ("sunset", "river", "lamp", "moon", "wind"), (
        "天快黑了。", "下班了吗？", "今天辛苦了。", "晚饭吃清淡点。",
        "路灯亮起来了。", "该收个尾了。", "明天再弄。", "回家路上慢点。",
        "晚上别吃太撑。", "我陪你走一段。")),
    ("night", "夜里", (((21, 0), (23, 59)), ((0, 0), (6, 30))), ("sleep", "blink_closed", "idle"),
     ("moon", "lamp", "phone", "quilt", "star"), (
        "夜深了。", "该准备睡了。", "手机放远一点。", "灯关小一点。",
        "明天再看。", "眼睛该休息了。", "被子盖好。", "晚安。",
        "我陪你安静一会儿。", "困了就睡吧。")),
    ("system", "系统状态", None, ("idle", "pose_shift"),
     ("battery", "wifi", "loading", "gear", "signal"), (
        "电量不多了。", "先省点电。", "网断了。", "我等等再说话。",
        "加载有点慢。", "系统在忙。", "别急，我在。", "我先安静待着。",
        "连接回来了。", "缓存清一清。")),
    ("idle", "闲时", None, ("idle", "pose_tiptoe", "wave"),
     ("feather", "window", "flower", "heart", "cloud"), (
        "你在忙什么？", "我看看你。", "窗边有风。", "羽毛有点痒。",
        "今天天气不错。", "我在这儿。", "要不要休息？", "我数到十。",
        "发呆中。", "陪你一会儿。", "我刚刚在数窗外的车。", "桌面有点乱，我帮你看着。",
        "你不动，我就陪着你。", "今天的风好像变凉了。", "我在想晚饭吃什么。",
        "要不要听一首歌？", "你忙完了叫我。", "杯子里的水还剩一半。",
        "窗外好像有只鸟。", "我就安安静静待着。")),
]


def _build():
    scenes = []
    for gi, (group, title, hours, faces, props, lines) in enumerate(_GROUPS):
        for i, line in enumerate(lines):
            scenes.append({
                "key": "%s_%02d" % (group, i + 1),
                "group": group,
                "title": "%s · %d" % (title, i + 1),
                "line": line,
                "prop": props[i % len(props)],
                "face": faces[i % len(faces)],
                "hours": hours,
                "dur": 8 + (i % 4) * 2,
            })
    return scenes


LIFE_MOMENTS = _build()
assert len(LIFE_MOMENTS) == 130


def in_window(now, hours):
    if not hours:
        return True
    hm = now.hour * 60 + now.minute
    for a, b in hours:
        if a[0] * 60 + a[1] <= hm <= b[0] * 60 + b[1]:
            return True
    return False


def local_line(scene, city):
    """地域只替换早饭和傍晚的固定口吻，其余保持原句。"""
    if scene["group"] not in ("breakfast", "evening"):
        return scene["line"]
    loc = LOCALE.get((city or "").strip())
    if not loc:
        return scene["line"]
    if scene["group"] == "breakfast" and scene["key"].endswith("01"):
        return loc["breakfast"]
    if scene["group"] == "evening" and scene["key"].endswith("01"):
        return loc["walk"]
    return scene["line"]


# 一天只出现一次的组：起床/洗漱/三餐/傍晚/夜里这些有明确时段的事，
# 重复出现会很怪（比如一早上吃三次早饭），其余“工作/休息/闲时/系统”可以多次。
ONCE_A_DAY_GROUPS = ("wake", "wash", "breakfast", "noon", "evening", "night")


def _last_ts(last, key):
    """上次出现时间：状态文件被手改成字符串/None 时当作 0，别让挑片段直接抛异常。"""
    try:
        v = float(last.get(key, 0.0))
    except Exception:
        return 0.0
    return v if v == v else 0.0


def choose(now=None, city=CITY_FALLBACK, online=True, battery=None, quiet=False,
           seen=None, groups_seen=None, last=None):
    """按真实时间挑一个片段；系统异常优先，其次当前时段，最后闲时。

    seen：今天已经出现过的片段 key，优先不重复；
    groups_seen：今天已经出现过的一次性组，用来避免“一天吃三次早饭”；
    last：key 上次出现的时间戳；实在全说完了，挑最久没说的，避免随机撞最近一句。
    """
    now = now or datetime.datetime.now()
    seen = seen or set()
    groups_seen = groups_seen or set()
    last = last or {}
    try:
        low_batt = battery is not None and float(battery) <= 20
    except Exception:
        low_batt = False
    special = (not online) or low_batt
    if special:
        pool = [s for s in LIFE_MOMENTS if s["group"] == "system"]
    else:
        pool = [s for s in LIFE_MOMENTS
                if s["group"] not in ("idle", "system") and in_window(now, s["hours"])]
        if not pool:
            pool = [s for s in LIFE_MOMENTS if s["group"] == "idle"]
    if quiet:
        pool = [s for s in pool if s["group"] in ("idle", "rest")]
    # 今天说过的不再说；起床/早饭/午饭/傍晚/夜里这类有明确时段的事一天只出现一次，
    # 否则一会儿功夫能吃三顿早饭。
    eligible = [s for s in pool
                if not (s["group"] in ONCE_A_DAY_GROUPS and s["group"] in groups_seen)]
    fresh = [s for s in eligible if s["key"] not in seen]
    if not fresh and not special:
        # 当前时段的话说完了（旧逻辑会一直在工作/休息里打转）：
        # 先借闲时和另外可重复的组，优先仍没出现过的。
        pool = [s for s in LIFE_MOMENTS
                if s["group"] not in ONCE_A_DAY_GROUPS and s["group"] != "system"
                and (not quiet or s["group"] in ("idle", "rest"))]
        fresh = [s for s in pool if s["key"] not in seen]
    if fresh:
        pool = fresh
    elif eligible:
        # 全都说过了：从最久没出现的前 5 条里挑，别每几分钟就撞回同一句。
        base = eligible if special else pool
        pool = sorted(base, key=lambda s: _last_ts(last, s["key"]))[:5]
    else:
        pool = [s for s in LIFE_MOMENTS
                if s["group"] not in ONCE_A_DAY_GROUPS and s["group"] != "system"]
        pool = sorted(pool, key=lambda s: _last_ts(last, s["key"]))[:5]
    if not pool:
        pool = LIFE_MOMENTS
    scene = random.choice(pool)
    scene = dict(scene)
    scene["line"] = local_line(scene, city)
    return scene


def detect_city(timeout=2.5):
    """用电脑的公网出口猜城市；失败返回 None（调用方保留武汉）。"""
    urls = (
        "https://ipapi.co/json/",
        "https://ipinfo.io/json",
    )
    for url in urls:
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": "XiaoyuPet/updater"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            city = (data.get("city") or "").strip()
            region = (data.get("region") or "").strip()
            key = (region or city).lower()
            if key in REGION_CITY:
                return REGION_CITY[key]
            if city:
                return city
            if region:
                return region
        except Exception:
            continue
    return None


def network_online(timeout=0.8):
    for host in ("www.baidu.com", "www.qq.com"):
        try:
            socket.create_connection((host, 80), timeout=timeout).close()
            return True
        except Exception:
            continue
    return False
