# -*- coding: utf-8 -*-
"""把 pet\\assets 里的立绘打包成加密资源包 assets.pak。

用法（在 小羽桌宠 目录）：
    & "D:\\soft\\Python313\\python.exe" -X utf8 tools\\pack_assets.py
参数可省，默认 src=pet\\assets、out=dist\\小羽桌宠\\assets.pak。

格式：b"XYPAK1\\n" + nonce(12) + AES-256-GCM 密文
    明文 = 4 字节头长度 + JSON 头 + 各文件原始字节拼接
    头里只有文件名 → [偏移, 长度]，内容全是密文，改名/改字节都会解密失败。
密钥：口令 "fornowAI" 经 PBKDF2-HMAC-SHA256 派生（120000 轮）。
"""
import argparse
import json
import os
import struct
import sys

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

MAGIC = b"XYPAK1\n"
PASSPHRASE = "fornowAI"
SALT = b"XiaoyuPet-assets-v1"
ROUNDS = 120000


def make_key(passphrase=PASSPHRASE, salt=SALT, rounds=ROUNDS):
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=rounds)
    return kdf.derive(passphrase.encode("utf-8"))


def pack(src, out, passphrase=PASSPHRASE, extra=None):
    names = sorted(os.listdir(src))
    names = [n for n in names if os.path.isfile(os.path.join(src, n))]
    if not names:
        raise SystemExit("源目录里没有文件：%s" % src)
    data, entries = b"", {}
    for n in names:
        raw = open(os.path.join(src, n), "rb").read()
        entries[n] = [len(data), len(raw)]
        data += raw
    for path, entry_name in (extra or []):
        if os.path.isfile(path):
            raw = open(path, "rb").read()
            entries[entry_name] = [len(data), len(raw)]
            data += raw
    head = json.dumps({"v": 1, "entries": entries}, ensure_ascii=False,
                      separators=(",", ":")).encode("utf-8")
    plain = struct.pack("<I", len(head)) + head + data
    key = make_key(passphrase)
    nonce = os.urandom(12)
    blob = MAGIC + nonce + AESGCM(key).encrypt(nonce, plain, None)
    d = os.path.dirname(out)
    if d:
        os.makedirs(d, exist_ok=True)
    with open(out, "wb") as f:
        f.write(blob)
    print("已写入 %s" % out)
    print("  条目 %d 个，明文 %.1f KB，包体 %.1f KB"
          % (len(names), len(plain) / 1024.0, len(blob) / 1024.0))
    print("  密钥：口令 %r（PBKDF2-SHA256 %d 轮）" % (passphrase, ROUNDS))


def main():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=os.path.join(root, "pet", "assets"))
    ap.add_argument("--out", default=os.path.join(root, "dist", "小羽桌宠", "assets.pak"))
    ap.add_argument("--passphrase", default=PASSPHRASE)
    a = ap.parse_args()
    pack(a.src, a.out, a.passphrase,
         extra=[(os.path.join(root, "pet", "icon.png"), "icon.png")])


if __name__ == "__main__":
    sys.exit(main())
