# -*- coding: utf-8 -*-
"""小羽素材构建：绿幕抠图 → 统一对齐 → 只替换眼/眼皮像素的整帧合成。"""
import hashlib
import json
import os
import urllib.request

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(BASE, "pet", "assets")
RAW = os.path.join(BASE, "_ref_frames", "raw")
DBG = os.path.join(BASE, "_ref_frames")
os.makedirs(OUT, exist_ok=True)
os.makedirs(RAW, exist_ok=True)

SRC = {
    "idle": "https://aka.doubaocdn.com/s/FO5hWWuUyH",
    "wave": "https://aka.doubaocdn.com/s/Mgyn5WtmAz",
    "sleep": "https://aka.doubaocdn.com/s/bqdqdQoRoo",
    "happy": "https://aka.doubaocdn.com/s/adq0ukW5mt",
    "blink_half": "https://aka.doubaocdn.com/s/DWXL5tj1r8",
    "blink_closed": "https://aka.doubaocdn.com/s/8xmMIiWWP7",
    "eyes_right": "https://aka.doubaocdn.com/s/tj75KQSdms",
    "eyes_left": "https://aka.doubaocdn.com/s/VIJgQ04JUO",
    "eyes_up": "https://aka.doubaocdn.com/s/qFGFsSbLpL",
    "eyes_down": "https://aka.doubaocdn.com/s/xIsoTnkcd2",
    "pose_tiptoe": "https://aka.doubaocdn.com/s/n3ilr3Cp8X",
    # 换脚帧重做：旧图小腿被裁掉一截，用户反馈"小腿消失"
    "pose_shift": "https://aka.doubaocdn.com/s/HY3B7Zu90V",
    # 侧身行走两帧（朝向画面右侧），程序里向左走时水平翻转
    "walk_a": "https://aka.doubaocdn.com/s/qFGd2BmLrT",
    "walk_b": "https://aka.doubaocdn.com/s/BJ0omIbM5Q",
    # 顶部扒边帧已废弃（用户口径：上边不贴边，只保留侧边探身 + 底边探头），见 CLING_DROPPED 说明
}
# 单独输出的小羽毛形态（贴边静息时用），不参与统一画布
# 第 10 批：一对小翅膀 → 一小片羽毛（只露一根，尽量不挡屏幕）
WING_SRC = "https://aka.doubaocdn.com/s/QocCikGTyI"
# 贴侧边用：全身站姿、单手扣住竖直边、单边羽翼，整身都在（只被"墙"挡住一条）
# 第 10 批重做：之前只到腰，用户要求"没被墙挡住的身体都显示出来"
PEEK_SRC = "https://aka.doubaocdn.com/s/1aZv6xVLz9"
PEEK_RATIO = 1.0
PEEK_KEEP = 1.0       # 原版本图把腰以下补全后就是整身，全都留着
# 贴下边用：半张脸 + 两只小手抓住底边探出头（参考 桌面\暗中观察.webp）
HEAD_SRC = "https://aka.doubaocdn.com/s/yfdVcUTNat"
HEAD_RATIO = 0.34
TARGET_H = 480
CANVAS_W = 408          # 固定画布：改画布会让眼框、char_box、peek/head 的贴合位置全部漂移
CANVAS_H = 517


def download(name, url):
    # 文件名带上 URL 指纹：换图后不会误用上一次的缓存图
    tag = hashlib.sha1(url.encode("utf-8")).hexdigest()[:8]
    p = os.path.join(RAW, "%s_%s.png" % (name, tag))
    if os.path.exists(p) and os.path.getsize(p) > 100000:
        return p
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=180) as r, open(p, "wb") as f:
        f.write(r.read())
    return p


def key_out(img):
    from scipy import ndimage
    a = np.asarray(img.convert("RGB")).astype(np.float32)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    greenness = g - np.maximum(r, b)
    alpha = np.clip((70.0 - greenness) / 45.0, 0.0, 1.0)
    mask = (alpha > 0.3).astype(np.uint8)
    mask = ndimage.binary_erosion(mask, iterations=1)
    filled = ndimage.binary_fill_holes(mask)
    keep = ndimage.binary_dilation(filled, iterations=1)
    alpha = np.where(keep, alpha, 0.0)

    core = alpha > 0.85
    if core.any():
        dist, idx = ndimage.distance_transform_edt(~core, return_indices=True)
        fixed = a.copy()
        for c in range(3):
            src = a[..., c][tuple(idx[:, ~core])]
            fixed[..., c][~core] = src
        a = fixed

    am = Image.fromarray((alpha * 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(0.8))
    alpha = np.asarray(am).astype(np.float32) / 255.0
    out = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    out.putalpha(Image.fromarray((alpha * 255).astype(np.uint8), "L"))
    return out


def compose_eyes(base, var, win, thresh=45):
    """把 var 中真正变化过的像素（眼球/眼皮）盖到 base 上，其余像素保持 base 原样。"""
    from scipy import ndimage
    b = np.asarray(base, dtype=np.float32)
    v = np.asarray(var, dtype=np.float32)
    diff = np.abs(v[..., :3] - b[..., :3]).max(axis=2)
    m = (diff > thresh) & win
    m = ndimage.binary_dilation(m, iterations=2)
    m = ndimage.gaussian_filter(m.astype(np.float32), sigma=1.2)
    m = np.clip(m, 0, 1)[..., None]
    rgb = v[..., :3] * m + b[..., :3] * (1 - m)
    m2 = m[..., 0]
    alpha = np.where(m2 > 0.5, np.maximum(v[..., 3], b[..., 3]), b[..., 3])[..., None]
    out = np.concatenate([rgb, alpha], axis=2)
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGBA")


def iris_mask(img):
    """虹膜是暖橙色，头发是灰调浅棕：用 R-B 差值把虹膜分出来。"""
    a = np.asarray(img.convert("RGB"), dtype=np.float32)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    return (r > 130) & (r - b > 70) & (r - g > 25) & (g > 40)


def iris_map(img):
    """虹膜（橙褐）+ 瞳孔的像素掩码。

    阈值要卡严：头发是浅棕（R-B≈55），用宽松的橙色条件会把整片刘海算成虹膜，
    那样平移"虹膜"等于把头发搬家。这里要求蓝通道明显偏低（R-B>80、R-G>40）。
    """
    a = np.asarray(img.convert("RGB")).astype(np.int32)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    return (r > 120) & (b < 130) & (r - b > 80) & (r - g > 40)


def synth_gaze(base, boxes, dx, dy):
    """把整个眼球（眼白 + 虹膜 + 瞳孔 + 高光）在眼眶椭圆内整体平移，合成"看向某处"。

    只搬橙色像素会把深色瞳孔环留下、搬出满眼碎点；先抹白再搬又会留下一圈月牙形
    白边。整颗眼球刚性平移才是真实状态：眼白跟着走，空出来的一侧用眼白色补，
    接缝只落在眼眶内缘。
    """
    from scipy import ndimage

    a = np.asarray(base).astype(np.float32)
    rgb = a[..., :3].copy()
    src_rgb = rgb.copy()

    for (x0, y0, x1, y1) in boxes:
        cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        rx, ry = (x1 - x0) / 2.0 - 4.0, (y1 - y0) / 2.0 - 5.0
        yy, xx = np.mgrid[0:rgb.shape[0], 0:rgb.shape[1]]
        socket = (((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2) <= 1.0
        if socket.sum() < 20:
            continue

        bright = socket & (src_rgb.mean(axis=2) > 205)
        sclera = np.median(src_rgb[bright], axis=0) if bright.any() else np.array([252, 250, 250], np.float32)

        ys, xs = np.where(socket)
        ny, nx = ys + dy, xs + dx
        keep = (ny >= 0) & (ny < rgb.shape[0]) & (nx >= 0) & (nx < rgb.shape[1])
        rgb[ny[keep], nx[keep]] = src_rgb[ys[keep], xs[keep]]

        # 空出来的那一条用眼白色补上，靠眼眶内缘 1px 软过渡
        covered = np.zeros(socket.shape, dtype=bool)
        covered[ny[keep], nx[keep]] = True
        vac = socket & ~covered
        inner = ndimage.distance_transform_edt(socket)
        wm = np.clip(inner / 1.3, 0, 1)[..., None] * vac[..., None]
        rgb = rgb * (1 - wm) + sclera[None, None, :] * wm

    out = np.dstack([np.clip(rgb, 0, 255), a[..., 3]]).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


def eye_boxes(img, ib=None):
    """用虹膜（橙褐小块）定位双眼，再向外扩到包住眼白、睫毛和上眼皮。"""
    from scipy import ndimage

    ib = ib or img.getbbox()
    ax, ay, bx2, by2 = ib
    cw, ch = bx2 - ax, by2 - ay
    band = np.zeros((img.height, img.width), dtype=bool)
    band[ay + int(ch * 0.05):ay + int(ch * 0.20),
         ax + int(cw * 0.35):ax + int(cw * 0.80)] = True

    m = iris_map(img) & band
    lab, n = ndimage.label(ndimage.binary_closing(m, iterations=1))
    comps = []
    for i in range(1, n + 1):
        ys, xs = np.where(lab == i)
        if len(xs) < 12:
            continue
        comps.append((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1, len(xs)))
    comps.sort(key=lambda c: -c[4])
    comps = comps[:2]
    comps.sort(key=lambda c: c[0])
    print("iris blobs", comps)
    out = []
    for c in comps:
        px, py = 7, 7
        out.append((max(0, c[0] - px), max(0, c[1] - py), min(img.width, c[2] + px), min(img.height, c[3] + py)))
    return out


def best_shift(base, var, box, rng=8):
    """在 box 区域内搜索使 var 与 base 最接近的整像素平移量。

    变体图虽然保持同一角色，但整张脸相对 idle 常有 1~4px 的整体位移，
    不做对位就直接按同坐标贴眼，会把眼睛贴成"眼睛消失"或"重影"。
    """
    b = np.asarray(base.convert("RGB"), dtype=np.float32)[box[1]:box[3], box[0]:box[2]]
    v = np.asarray(var.convert("RGB"), dtype=np.float32)
    h, w = b.shape[:2]
    best = (0, 0, 1e18)
    for dy in range(-rng, rng + 1):
        for dx in range(-rng, rng + 1):
            yy0, xx0 = box[1] + dy, box[0] + dx
            if yy0 < 0 or xx0 < 0 or yy0 + h > v.shape[0] or xx0 + w > v.shape[1]:
                continue
            cand = v[yy0:yy0 + h, xx0:xx0 + w]
            sad = float(np.abs(cand - b).mean())
            if sad < best[2]:
                best = (dx, dy, sad)
    return best


def shift_image(img, dx, dy, bg=None):
    """把图像整体平移，空出来的地方用邻边像素填（透明底）。"""
    from PIL import ImageChops
    w, h = img.size
    return ImageChops.offset(img, dx, dy)


def paste_eye(base, var, box, feather=1.6):
    """把 var 里的眼睛按椭圆软遮罩贴到 base 上。

    用椭圆而不是矩形：眼睛本身是圆的，椭圆遮罩的外缘离眼白边界还有 2~3px，
    羽化之后接缝落在睫毛和眼皮上，看不出来。矩形遮罩必定会在框线上留切口。
    """
    res = base.copy()
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    mask = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(mask)
    d.ellipse([1, 1, w - 2, h - 2], fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(feather))
    patch = var.crop(box)
    a0 = np.asarray(patch)[..., 3].astype(np.float32)
    a1 = np.asarray(mask).astype(np.float32)
    alpha = np.clip(a0 * a1 / 255.0, 0, 255).astype(np.uint8)
    patch.putalpha(Image.fromarray(alpha, "L"))
    res.alpha_composite(patch, (x0, y0))
    return res


def paste_soft(base, var, box, pad=2, blur=0.9):
    """把 var 中 box 区域贴到 base 上：内部完全不透明，只有边缘 2px 羽化。

    注意 blur 不能大：眼框只有二十来像素，GaussianBlur 半径一大，
    遮罩中心就到不了 255，贴出来会是半透明的一层"白雾"。
    """
    res = base.copy()
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    mask = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(mask)
    d.rectangle([pad, pad, w - pad - 1, h - pad - 1], fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(blur))
    patch = var.crop(box)
    a0 = np.asarray(patch)[..., 3].astype(np.float32)
    a1 = np.asarray(mask).astype(np.float32)
    alpha = np.clip(a0 * a1 / 255.0, 0, 255).astype(np.uint8)
    patch.putalpha(Image.fromarray(alpha, "L"))
    res.alpha_composite(patch, (x0, y0))
    return res


def despeckle(img, min_area=140):
    """去掉抠图后残留的孤立小碎块（扒边图横条扫尾会留下几像素的小横线）。"""
    from scipy import ndimage
    a = np.asarray(img.convert("RGBA")).copy()
    lab, n = ndimage.label(a[..., 3] > 40)
    if n == 0:
        return img
    sizes = ndimage.sum(np.ones_like(lab), lab, range(1, n + 1))
    for i, s in enumerate(sizes, start=1):
        if s < min_area:
            a[lab == i] = 0
    return Image.fromarray(a, "RGBA")


def strip_white_band(img):
    """扒边原图上方被模型画了一条白色"桌沿"横带，抠图后会留一块实心白板。

    做法：先找出"整行几乎都是白/浅灰"的行（横带特征），把这些行里低饱和的
    浅色像素改涂成纯绿，随后交给 key_out 当背景去掉；手指、头发、皮肤不是
    低饱和浅色，会原样保留，所以抓握的手指不会被削掉。
    """
    a = np.asarray(img.convert("RGB")).copy()
    rgb = a.astype(np.int16)
    light = (rgb.min(axis=2) > 195) & ((rgb.max(axis=2) - rgb.min(axis=2)) < 22)
    rows = light.mean(axis=1) > 0.5
    if rows.any():
        # 向上下各扩几行：横条边缘有一两条抗锯齿灰线，不扩会留下"发丝"状残边
        from scipy import ndimage
        rows = ndimage.binary_dilation(rows, iterations=12)
        band = rows[:, None] & ((rgb.max(axis=2) - rgb.min(axis=2)) < 45) & (rgb.min(axis=2) > 120)
        print("cling white band rows", int(rows.sum()), "of", a.shape[0])
        a[band] = (0, 255, 0)
    return Image.fromarray(a, "RGB")


def cut_left_wall(img):
    """探身图左侧被模型画了一整块浅色"墙"。墙面在画面上不产生任何有用信息，
    只会变成桌面上一块死白，所以按几何裁掉：找到上半部分第一列纯绿的位置，
    那里就是墙的右边缘，从该列往右才是人物。"""
    a = np.asarray(img.convert("RGB")).astype(np.int16)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    green = (g - np.maximum(r, b)) > 50
    y0 = int(a.shape[0] * 0.06)
    edge = None
    for y in range(y0, int(a.shape[0] * 0.14), 6):
        xs = np.where(green[y])[0]
        if xs.size:
            x = int(xs[0])
            edge = x if edge is None else max(edge, x)
    if edge is None or edge < 1:
        return img
    print("peek wall edge", edge)
    return img.crop((edge, 0, img.width, img.height))


def cut_right_wall(img):
    """全身扒边图里模型又画了一根通顶的白色/浅灰"柱子"当墙。

    这次不能整块裁掉：柱子右边什么都没有，柱子左边是人物全身。
    按几何裁：在右半边找"整列几乎都是浅色低饱和"的列，最左那一列就是柱子的
    左边缘，画面从那里截断 —— 手指扣在柱子上会被截掉一点点，看起来正好是
    "手扣住屏幕边"。
    """
    a = np.asarray(img.convert("RGB")).astype(np.int16)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    green = (g - np.maximum(r, b)) > 50
    light = (a.min(axis=2) > 150) & ((a.max(axis=2) - a.min(axis=2)) < 30)
    h = a.shape[0]
    cols_light = light.mean(axis=0)
    cols_green = green.mean(axis=0)
    x0 = int(img.width * 0.45)
    edge = None
    for x in range(x0, img.width):
        if cols_light[x] > 0.90 and cols_green[x] < 0.12:
            edge = x
            break
    if edge is None or edge < 1:
        print("side wall: not found")
        return img
    # 柱子左边缘有一两像素的灰阴影：从 edge 往回退，直到列颜色不再是中性灰
    neutral = ((a.max(axis=2) - a.min(axis=2)) < 18) & (a.min(axis=2) > 110)
    cols_neutral = neutral.mean(axis=0)
    cut = edge
    while cut > x0 and cols_neutral[cut - 1] > 0.5 and cols_green[cut - 1] < 0.2:
        cut -= 1
    cut = max(x0, cut - 12)     # 再往里收 12px：把柱子的抗锯齿浅边也切掉
    print("side wall edge", edge, "cut at", cut)
    return img.crop((0, 0, cut, img.height))


def head_width(img, bb):
    """头部最宽处的像素数，用来核对各姿态之间"头有没有被偷偷改大小"。"""
    a = np.asarray(img)[..., 3]
    y0, y1 = bb[1], bb[3]
    band = a[y0 + int((y1 - y0) * 0.04):y0 + int((y1 - y0) * 0.20)]
    widths = (band > 40).sum(axis=1)
    return int(widths.max()) if len(widths) else 0


def main():
    keyed = {}
    for n, u in SRC.items():
        keyed[n] = key_out(Image.open(download(n, u)))

    # 每帧先按自己的方式归一化：站姿统一缩放到 480 高；蹲坐帧按"头部大小不变"换算
    # （实测 0.62 会让她的头比站着时小两成，用户要求蹲下不改大小，故 0.79）。
    # 再一起摆进同一块画布（底部对齐、水平居中），这样蹲下也不会被裁掉。
    bboxes = {n: im.getbbox() for n, im in keyed.items()}
    for n, bb in bboxes.items():
        print("bbox", n, bb)

    idle_h = bboxes["idle"][3] - bboxes["idle"][1]
    main_scale = TARGET_H / float(idle_h)
    seated = {"sleep": 0.79}
    targets = {n: (TARGET_H * seated.get(n, 1.0)) for n in keyed}

    pieces = {}
    for n, im in keyed.items():
        bb = bboxes[n]
        crop = im.crop(bb)
        s = targets[n] / float(bb[3] - bb[1])
        pieces[n] = crop.resize((max(1, int(round(crop.width * s))), int(round(crop.height * s))), Image.LANCZOS)

    # 画布尺寸固定下来（以前是取"最高的那帧"=旧的上边扒边帧 1.06×480 撑到 517）。
    # 顶部扒边帧已废弃，这里用常量钉死 W/H，保证眼框、char_box、parts.json 里的坐标全部不变。
    W = max(CANVAS_W, max(p.width for p in pieces.values()) + 8)
    H = max(CANVAS_H, max(p.height for p in pieces.values()) + 8)
    print("canvas", (W, H))

    aligned = {}
    for n, p in pieces.items():
        lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        lay.alpha_composite(p, ((W - p.width) // 2, H - 4 - p.height))
        aligned[n] = lay
        lay.save(os.path.join(OUT, n + ".png"))

    ib = aligned["idle"].getbbox()
    print("idle inside canvas", ib)
    for n in ("idle", "sleep", "walk_a", "walk_b", "pose_shift", "pose_tiptoe", "wave"):
        bb = aligned[n].getbbox()
        print("head width", n, head_width(aligned[n], bb), "box", bb)

    # 定位双眼区域，只替换眼部矩形，保留脸、鼻子、嘴巴原样
    boxes = eye_boxes(aligned["idle"], ib)
    print("eye boxes", boxes)
    win = np.zeros((H, W), dtype=bool)
    for bx in boxes:
        win[bx[1]:bx[3], bx[0]:bx[2]] = True

    # 眼神帧：在 idle 上整体平移眼球圆盘（左右 ±2px、上下 ±2px）。
    # 生成变体里眼睛的形状/大小和 idle 不一致，直接贴会把眼白贴糊，只能用合成。
    gaze = {"eye_left": (-2, 0), "eye_right": (2, 0), "eye_up": (0, -2), "eye_down": (0, 2)}
    stats = {}
    for dst, (dx, dy) in gaze.items():
        comp = synth_gaze(aligned["idle"], boxes, dx, dy)
        comp.save(os.path.join(OUT, dst + ".png"))
        b = np.asarray(aligned["idle"], dtype=np.int16)
        v = np.asarray(comp, dtype=np.int16)
        stats[dst] = int((np.abs(v - b).max(axis=2) > 20).sum())
        print(dst, "gaze", (dx, dy), "changed px", stats[dst])

    # 闭眼帧：变体图上的闭眼画得很干净，对齐后按椭圆软遮罩贴过来
    face_box = (ib[0], ib[1] + int((ib[3] - ib[1]) * 0.05),
                ib[2], ib[1] + int((ib[3] - ib[1]) * 0.24))
    sdx, sdy, sad = best_shift(aligned["idle"], aligned["blink_closed"], face_box, rng=7)
    var = shift_image(aligned["blink_closed"], sdx, sdy)
    comp = aligned["idle"].copy()
    for bx in boxes:
        comp = paste_eye(comp, var, bx)
    comp.save(os.path.join(OUT, "blink_closed.png"))
    b = np.asarray(aligned["idle"], dtype=np.int16)
    v = np.asarray(comp, dtype=np.int16)
    stats["blink_closed"] = int((np.abs(v - b).max(axis=2) > 20).sum())
    print("blink_closed shift", (sdx, sdy), "changed px", stats["blink_closed"])

    # 闭眼帧不需要单独处理：上面 gaze 表里已经覆盖 blink_closed

    # 半闭眼框不需要：眨眼走"睁开 → 闭合 → 睁开"两段，闭合帧已经很干净
    half_path = os.path.join(OUT, "blink_half.png")
    if os.path.exists(half_path):
        os.remove(half_path)

    # 贴侧边扒墙：原版本图把腰以下补全，左侧那面浅色"墙"用 cut_left_wall 按几何裁掉，
    # 裁完人物左边缘就是"看不见的墙"，手看起来扣在屏幕边上
    peek_raw = Image.open(download("peek", PEEK_SRC))
    peek_raw = cut_left_wall(peek_raw)
    peek = key_out(peek_raw)
    peek = despeckle(peek, 120)
    pa = np.asarray(peek.split()[3])
    prows = np.where((pa > 60).any(axis=1))[0]
    pcols = np.where((pa > 60).any(axis=0))[0]
    pb = (int(pcols[0]), int(prows[0]), int(pcols[-1]) + 1, int(prows[-1]) + 1)
    peek_frac = 0.0   # 裁切后手正好压在图像左边缘，墙面在 x=0
    pc = peek.crop(pb)
    # 只要上面一小截被墙挡住，腰以下整身都在；需要缩短就改 PEEK_KEEP
    keep_h = max(1, int(round(pc.height * PEEK_KEEP)))
    pc = pc.crop((0, 0, pc.width, keep_h))
    ph = int(round(TARGET_H * PEEK_RATIO))
    fit = ph / float(pc.height)
    pc = pc.resize((max(1, int(round(pc.width * fit))), ph), Image.LANCZOS)
    pc.save(os.path.join(OUT, "peek.png"))
    print("peek", pb, "kept", keep_h, "frac", round(peek_frac, 3), "->", pc.size)

    # 贴下边只探头：半张脸 + 两只手抓着底边，底边正好是手指扣住的那条线
    head = key_out(Image.open(download("head", HEAD_SRC)))
    head = despeckle(head, 200)
    ha = np.asarray(head.split()[3])
    hrows = np.where((ha > 60).any(axis=1))[0]
    hcols = np.where((ha > 60).any(axis=0))[0]
    hb = (int(hcols[0]), int(hrows[0]), int(hcols[-1]) + 1, int(hrows[-1]) + 1)
    hcrop = head.crop(hb)
    hh = int(round(TARGET_H * HEAD_RATIO))
    hfit = hh / float(hcrop.height)
    hcrop = hcrop.resize((max(1, int(round(hcrop.width * hfit))), hh), Image.LANCZOS)
    hcrop.save(os.path.join(OUT, "head.png"))
    print("head", hb, "->", hcrop.size)

    with open(os.path.join(OUT, "parts.json"), "w", encoding="utf-8") as f:
        json.dump({"char_height": TARGET_H, "canvas_w": W, "canvas_h": H,
                   "char_box": {"x": ib[0], "y": ib[1], "w": ib[2] - ib[0], "h": ib[3] - ib[1]},
                   "peek_frac": 0.0, "peek_ratio": PEEK_RATIO,
                   "head_ratio": HEAD_RATIO, "head_w": hcrop.width, "head_h": hcrop.height,
                   "frames": stats}, f, ensure_ascii=False, indent=2)

    # 小羽毛形态：贴边静息时只露这一小片羽毛，靠鼠标靠近闪光唤醒
    wing = key_out(Image.open(download("wing", WING_SRC)))
    al = np.asarray(wing.split()[3])
    solid = al > 60
    rows = np.where(solid.any(axis=1))[0]
    cols = np.where(solid.any(axis=0))[0]
    wb = (int(cols[0]), int(rows[0]), int(cols[-1]) + 1, int(rows[-1]) + 1)
    wc = wing.crop(wb)
    fit = 74.0 / max(wc.width, wc.height)     # 一小片，不再是 146px 的一对翅膀
    wc = wc.resize((max(1, int(round(wc.width * fit))), max(1, int(round(wc.height * fit))),), Image.LANCZOS)
    wing_canvas = Image.new("RGBA", (86, 86), (0, 0, 0, 0))
    wing_canvas.alpha_composite(wc, ((86 - wc.width) // 2, (86 - wc.height) // 2))
    wing_canvas.save(os.path.join(OUT, "wing.png"))
    print("feather", wb, "->", wc.size, wing_canvas.size)



    # 图标
    ic = aligned["idle"].convert("RGBA")
    ic.thumbnail((256, 256), Image.LANCZOS)
    canvas = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    canvas.paste(ic, ((256 - ic.width) // 2, 256 - ic.height), ic)
    canvas.save(os.path.join(BASE, "pet", "icon.png"))

    # 调试拼版：放大脸部，验证没有方形接缝、虹膜位置有变化
    specs = ["idle", "eye_left", "eye_right", "eye_up", "eye_down", "blink_closed"]
    tiles = []
    for s in specs:
        im = aligned["idle"] if s == "idle" else Image.open(os.path.join(OUT, s + ".png")).convert("RGBA")
        crop = im.crop(face_box)
        tiles.append(crop.resize((crop.width * 6, crop.height * 6), Image.LANCZOS))
    tw, th = tiles[0].size
    sheet = Image.new("RGBA", (tw * 3 + 20, th * 2 + 10), (255, 255, 255, 255))
    for i, t in enumerate(tiles):
        sheet.alpha_composite(t, ((i % 3) * (tw + 10), (i // 3) * (th + 10)))
    sheet.save(os.path.join(DBG, "debug_eye.png"))
    print("debug sheet", sheet.size)


if __name__ == "__main__":
    main()
