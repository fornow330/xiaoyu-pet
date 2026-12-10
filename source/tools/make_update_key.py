# -*- coding: utf-8 -*-
"""生成更新清单签名用的 Ed25519 密钥（只需跑一次）。

私钥写到 tools/update_signing_key.pem，公钥打印出来贴进 pet/update.py 的
UPDATE_PUBKEY_B64。私钥不要提交到公开仓库，也不要随安装包分发。
"""
import base64
import os

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    key_path = os.path.join(HERE, "update_signing_key.pem")
    if os.path.exists(key_path):
        print("私钥已存在，不覆盖：%s" % key_path)
    else:
        key = Ed25519PrivateKey.generate()
        pem = key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
        with open(key_path, "wb") as f:
            f.write(pem)
        try:
            os.chmod(key_path, 0o600)
        except Exception as exc:
            print("提示：没能收紧私钥权限（%s），请手动设为仅本人可读" % exc)
        print("已生成私钥：%s" % key_path)
    with open(key_path, "rb") as f:
        key = serialization.load_pem_private_key(f.read(), password=None)
    pub = key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    text = base64.b64encode(pub).decode("ascii")
    print("UPDATE_PUBKEY_B64 = %r" % text)


if __name__ == "__main__":
    main()
