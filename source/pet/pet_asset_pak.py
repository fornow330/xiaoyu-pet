# -*- coding: utf-8 -*-
"""加密资源包读取与素材 LRU —— 从小羽 main.py 抽出的模块级实现。

由 tools/extract_top_blocks2.py 生成；build(globals()) 负责双向注入：
调用时先用主文件当前全局填充本模块，再把本模块的导出名写回主文件。
"""
import json
import os
import sys

import softlog

APP_DIR = (os.path.dirname(os.path.abspath(sys.executable))
           if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(os.environ["APPDATA"], "XiaoyuPet")
ASSET_DIR = os.path.join(APP_DIR, "assets")
ASSET_PAK = os.path.join(APP_DIR, "assets.pak")
TTS_DIR = os.path.join(DATA_DIR, "tts")

_EXPORTS = ('APP_DIR', 'DATA_DIR', 'ASSET_DIR', 'ASSET_PAK', 'TTS_DIR', 'PAK_MAGIC', 'PAK_PASSPHRASE', 'PAK_SALT', 'PAK_ROUNDS', 'ASSETS', '_PAK_BODY', '_PAK_META', '_PAK_KEY_CACHE', '_ASSET_CACHE_MAX', '_pak_key', 'load_asset_pak', 'asset_bytes', 'asset_pixmap', 'app_icon')


def _seed(ns):
    for _k, _v in (ns or {}).items():
        if _k != "__builtins__":
            globals()[_k] = _v


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    ns.update({_n: globals()[_n] for _n in _EXPORTS})


# ------------------------------------------------- 资源包（加密的 assets.pak）
PAK_MAGIC = b"XYPAK1\n"
PAK_PASSPHRASE = "fornowAI"
PAK_SALT = b"XiaoyuPet-assets-v1"
PAK_ROUNDS = 120000
ASSETS = {}          # 文件名 → 原始字节（小 LRU）；pak 只保留一份解密正文
_PAK_BODY = None
_PAK_META = {}
_PAK_KEY_CACHE = [None]
_ASSET_CACHE_MAX = 48


def _pak_key():
    if _PAK_KEY_CACHE[0] is not None:
        return _PAK_KEY_CACHE[0]
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32,
                     salt=PAK_SALT, iterations=PAK_ROUNDS)
    key = kdf.derive(PAK_PASSPHRASE.encode("utf-8"))
    _PAK_KEY_CACHE[0] = key
    return key


def load_asset_pak(path):
    """读加密资源包；不存在或被改坏就返回空字典（这时退回读明文 assets 目录）。

    解密后的正文只留一份，具体条目按需切片并进小 LRU，不再把所有 PNG 字节各复制一份。
    """
    global _PAK_BODY, _PAK_META
    import struct
    try:
        with open(path, "rb") as f:
            blob = f.read()
    except Exception:
        return {}
    try:
        if not blob.startswith(PAK_MAGIC):
            return {}
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        head = blob[len(PAK_MAGIC):len(PAK_MAGIC) + 12]
        nonce, ct = head, blob[len(PAK_MAGIC) + 12:]
        plain = AESGCM(_pak_key()).decrypt(nonce, ct, None)
        n = struct.unpack("<I", plain[:4])[0]
        meta = json.loads(plain[4:4 + n].decode("utf-8"))
        _PAK_BODY = plain[4 + n:]
        _PAK_META = dict(meta.get("entries", {}))
        return {}
    except Exception:
        return {}


os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(TTS_DIR, exist_ok=True)

ASSETS = load_asset_pak(ASSET_PAK)


def asset_bytes(name):
    """取一份素材的原始字节：优先加密包（按需切片 + LRU），其次明文 assets 目录。"""
    if name in ASSETS:
        return _lru_get(ASSETS, name)
    ent = _PAK_META.get(name)
    if ent and _PAK_BODY is not None:
        try:
            off, size = int(ent[0]), int(ent[1])
            data = _PAK_BODY[off:off + size]
            _lru_put(ASSETS, name, data, _ASSET_CACHE_MAX)
            return data
        except Exception:
            softlog.log_exception('main.asset_bytes@535', gap=60)
            pass
    try:
        with open(os.path.join(ASSET_DIR, name), "rb") as f:
            return f.read()
    except Exception:
        return None


def asset_pixmap(name):
    data = asset_bytes(name)
    if not data:
        return None
    pm = QPixmap()
    return pm if pm.loadFromData(data) else None


def app_icon():
    """窗口/托盘图标：优先加密包里的 icon.png，其次同目录明文 icon.png。"""
    pm = asset_pixmap("icon.png")
    if pm is not None:
        return QIcon(pm)
    return QIcon(os.path.join(APP_DIR, "icon.png"))
