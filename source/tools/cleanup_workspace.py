# -*- coding: utf-8 -*-
"""工作区磁盘清理：只动构建产物和旧发布包，不碰源码与用户数据。

用法：
    python tools\\cleanup_workspace.py            # 只报告
    python tools\\cleanup_workspace.py --apply    # 真正删除

默认策略：
- releases/ 只留最新 1 个 zip；
- build/dist_*、build/work_* 只留最新 1 个版本；
- build/backup_* 留最近 3 个；
- build/*.log 只留最近 10 个；
- 永远不碰 pet/、assets、models/llm、%APPDATA%\\XiaoyuPet。
"""
from __future__ import annotations

import argparse
import os
import re
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_VERSIONED = re.compile(r"^(dist|work)_([0-9]+\.[0-9]+\.[0-9]+)$")


def _size(path):
    if os.path.isfile(path):
        return os.path.getsize(path)
    total = 0
    for base, _dirs, files in os.walk(path):
        for n in files:
            try:
                total += os.path.getsize(os.path.join(base, n))
            except OSError:
                pass
    return total


def _mtime(path):
    try:
        return os.path.getmtime(path)
    except OSError:
        return 0


def _version_key(v):
    return tuple(int(x) for x in v.split("."))


def plan():
    todo = []
    releases = os.path.join(ROOT, "releases")
    zips = sorted(
        (os.path.join(releases, n) for n in os.listdir(releases)
         if n.lower().endswith(".zip") and "小羽桌宠-v" in n) if os.path.isdir(releases) else [],
        key=_mtime, reverse=True)
    for p in zips[1:]:
        todo.append(("旧发布包", p))
    build = os.path.join(ROOT, "build")
    if os.path.isdir(build):
        versions = {}
        for n in os.listdir(build):
            m = _VERSIONED.match(n)
            if m:
                versions.setdefault(m.group(2), []).append(os.path.join(build, n))
        keep = set(sorted(versions, key=_version_key, reverse=True)[:1])
        for v, paths in versions.items():
            if v not in keep:
                todo.extend(("旧构建目录", p) for p in paths)
        backups = sorted((os.path.join(build, n) for n in os.listdir(build)
                          if n.startswith("backup_")), key=_mtime, reverse=True)
        for p in backups[3:]:
            todo.append(("旧备份", p))
        logs = sorted((os.path.join(build, n) for n in os.listdir(build)
                       if n.endswith(".log")), key=_mtime, reverse=True)
        for p in logs[10:]:
            todo.append(("旧日志", p))
    return todo


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="真正删除；默认只报告")
    args = ap.parse_args(argv)
    todo = plan()
    if not todo:
        print("没有可清理的内容。")
        return 0
    total = sum(_size(p) for _, p in todo)
    print("可清理 %d 项，共 %.1f MB：" % (len(todo), total / 1024.0 / 1024.0))
    for kind, p in todo:
        print("  %-10s %8.1f MB  %s" % (kind, _size(p) / 1024.0 / 1024.0, p))
    if not args.apply:
        print("\n这是预演。确认后加 --apply 才会删除。")
        return 0
    for _, p in todo:
        try:
            if os.path.isdir(p):
                shutil.rmtree(p)
            else:
                os.remove(p)
            print("已删除：%s" % p)
        except Exception as e:
            print("删除失败：%s (%s)" % (p, e))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
