# -*- coding: utf-8 -*-
"""一键诊断包：把日志、崩溃记录、脱敏配置和启动计时压成一个 zip。

设计原则：
- 只读收集，不修改用户配置；
- 配置里的 key/token/password 一律脱敏；
- 单个日志最多 1 MB，整个包最多压缩前 8 MB，避免导出卡死；
- 任何异常都返回 (False, 原因)，交给界面提示。
"""
from __future__ import annotations

import json
import os
import re
import softlog
import time
import zipfile

_SECRET_HINT = re.compile(r"(key|token|secret|password|passwd|cookie|auth)", re.I)
_MAX_FILE = 1024 * 1024
_MAX_TOTAL = 8 * 1024 * 1024


def _redact(obj):
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if _SECRET_HINT.search(str(k)):
                out[k] = "***"
            else:
                out[k] = _redact(v)
        return out
    if isinstance(obj, list):
        return [_redact(x) for x in obj]
    return obj


def _tail(path: str, max_bytes: int = _MAX_FILE) -> bytes:
    with open(path, "rb") as f:
        size = os.path.getsize(path)
        if size > max_bytes:
            f.seek(size - max_bytes)
            head = ("...（仅保留最后 %d 字节）\n" % max_bytes).encode("utf-8")
            return head + f.read()
        return f.read()


def _unique_zip_path(dest_dir: str, stamp: str) -> str:
    """同一秒点两次导出也不能覆盖上一份。"""
    out = os.path.join(dest_dir, "小羽诊断-%s.zip" % stamp)
    n = 2
    while os.path.exists(out):
        out = os.path.join(dest_dir, "小羽诊断-%s-%d.zip" % (stamp, n))
        n += 1
    return out


def export_bundle(dest_dir: str, info: dict, log_paths=None, config_path=None,
                  note: str = "") -> tuple:
    """生成 `小羽诊断-YYYYmmdd-HHMMSS.zip`，返回 (路径, None) 或 (None, 原因)。"""
    out = None
    try:
        os.makedirs(dest_dir, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        out = _unique_zip_path(dest_dir, stamp)
        total = 0
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            head = dict(info or {})
            head["generated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
            head["note"] = note
            z.writestr("diagnostics.json",
                       json.dumps(_redact(head), ensure_ascii=False, indent=2))
            for path in (log_paths or []):
                if not path or not os.path.isfile(path):
                    continue
                data = _tail(path)
                if total + len(data) > _MAX_TOTAL:
                    z.writestr("logs/SKIPPED.txt",
                               "日志总量超过 8MB，后续文件未收集：%s" % path)
                    break
                total += len(data)
                z.writestr("logs/" + os.path.basename(path), data)
            if config_path and os.path.isfile(config_path):
                try:
                    with open(config_path, "r", encoding="utf-8") as f:
                        cfg = json.load(f)
                    z.writestr("config.redacted.json",
                               json.dumps(_redact(cfg), ensure_ascii=False, indent=2))
                except Exception as e:
                    z.writestr("config.read_error.txt", str(e))
        return out, None
    except Exception as e:
        # 失败时删掉半截 zip，别让用户拿到一个打不开的诊断包
        if out:
            try:
                os.remove(out)
            except Exception:
                softlog.log_exception("diagnostics.cleanup", detail=out)
        return None, str(e)
