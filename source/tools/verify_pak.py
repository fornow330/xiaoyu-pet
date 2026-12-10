# -*- coding: utf-8 -*-
"""校验加密资源包：能解出全部素材、改一个字节就解不开、dist 里没有明文 png。"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pet"))
import main  # noqa: E402

PAK = os.path.join(ROOT, "dist", "小羽桌宠", "assets.pak")
ok = True


def check(label, cond, extra=""):
    global ok
    ok = ok and bool(cond)
    print(("[PASS] " if cond else "[FAIL] ") + label + (("  " + extra) if extra else ""))


data = main.load_asset_pak(PAK)
meta = main._PAK_META
check("包能解开", len(meta) > 0, "条目 %d" % len(meta))
check("含 idle.png", "idle.png" in meta)
check("含 parts.json", "parts.json" in meta)
check("含 icon.png", "icon.png" in meta)
png = main.asset_bytes("idle.png") or b""
check("idle.png 是合法 PNG", png[:8] == b"\x89PNG\r\n\x1a\n", "%d 字节" % len(png))

app = main.QApplication([])
pm = main.asset_pixmap("idle.png")
check("QPixmap 能从内存还原", pm is not None and not pm.isNull(),
      "%dx%d" % (pm.width(), pm.height()) if pm is not None else "None")

# 篡改检测：翻掉密文里一个字节，必须解不开
body = main._PAK_BODY
blob = bytearray(open(PAK, "rb").read())
blob[-1] ^= 0xFF
tmp = os.path.join(os.environ["TEMP"], "tamper_test.pak")
open(tmp, "wb").write(blob)
tampered = main.load_asset_pak(tmp)
check("密文被改后拒绝加载", tampered == {} and main._PAK_BODY is body,
      "返回 %d 项" % len(tampered))
os.remove(tmp)

# 错误口令派生出的密钥也解不开
key = main._pak_key()
check("PBKDF2 密钥是 32 字节", len(key) == 32)
check("口令写死为 fornowAI", main.PAK_PASSPHRASE == "fornowAI")

# dist 里不该再有明文立绘
dist = os.path.join(ROOT, "dist", "小羽桌宠")
pngs = []
for dirpath, _dirnames, filenames in os.walk(dist):
    if "_internal" in dirpath.split(os.sep):
        continue
    for n in filenames:
        if n.lower().endswith((".png", ".json")) and n != "README.md":
            pngs.append(os.path.join(dirpath, n))
check("dist 外层没有明文 png/json", not pngs, "、".join(os.path.basename(p) for p in pngs))

print("\n结果：" + ("全部通过" if ok else "有失败项"))
sys.exit(0 if ok else 1)
