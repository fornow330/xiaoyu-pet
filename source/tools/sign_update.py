# -*- coding: utf-8 -*-
"""给更新清单 version.json 加 Ed25519 签名（发布前跑一次）。

用法：
    python tools/sign_update.py path\to\version.json

会就地写入 "sigEd25519" 字段；私钥默认读 tools/update_signing_key.pem，
也可用环境变量 XY_UPDATE_KEY 指定。私钥不要提交到公开仓库。
"""
import base64
import json
import os
import sys

from cryptography.hazmat.primitives import serialization

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "pet"))

import update as pet_update  # noqa: E402


def sign_manifest(data, key_path):
    with open(key_path, "rb") as f:
        key = serialization.load_pem_private_key(f.read(), password=None)
    sig = key.sign(pet_update.manifest_payload(data))
    return base64.b64encode(sig).decode("ascii")


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    path = os.path.abspath(argv[1])
    key_path = os.environ.get("XY_UPDATE_KEY") or os.path.join(HERE, "update_signing_key.pem")
    if not os.path.exists(key_path):
        print("找不到私钥：%s（先跑 tools/make_update_key.py）" % key_path)
        return 1
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    data["sigEd25519"] = sign_manifest(data, key_path)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    state, note = pet_update.verify_manifest(data)
    print("已签名：%s\n自检：%s（%s）" % (path, state, note))
    return 0 if state == "ok" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
