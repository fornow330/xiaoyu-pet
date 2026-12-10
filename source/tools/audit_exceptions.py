# -*- coding: utf-8 -*-
"""异常处理审计：找出裸 except 和“except 里只有 pass”的静默点。

用法：
    D:\\soft\\Python313\\python.exe tools\\audit_exceptions.py
    D:\\soft\\Python313\\python.exe tools\\audit_exceptions.py --json audit.json
    D:\\soft\\Python313\\python.exe tools\\audit_exceptions.py --fail-over 20
    D:\\soft\\Python313\\python.exe tools\\audit_exceptions.py --write-baseline
    D:\\soft\\Python313\\python.exe tools\\audit_exceptions.py --baseline tools\\exception_baseline.json

只读扫描，不改代码；默认扫 pet/tools/tests，跳过 models、build 产物和缓存。
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIRS = {"models", "build", "dist", "releases", "__pycache__", ".git",
             "_archive", "trim_backup"}


def iter_py(paths):
    for base in paths:
        if os.path.isfile(base) and base.endswith(".py"):
            yield base
            continue
        for cur, dirs, names in os.walk(base):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            for name in names:
                if name.endswith(".py"):
                    yield os.path.join(cur, name)


def scan_file(path):
    """返回该文件的静默异常点列表；语法错误不拖垮整次审计。"""
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            tree = ast.parse(f.read(), filename=path)
    except (SyntaxError, UnicodeDecodeError, OSError) as exc:
        return [{"line": 0, "kind": "parse-error", "detail": str(exc)}]
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Try):
            continue
        for handler in node.handlers:
            body = handler.body or []
            silent = len(body) == 1 and isinstance(body[0], ast.Pass)
            bare = handler.type is None
            if not (silent or bare):
                continue
            kind = "bare" if bare else "silent-pass"
            found.append({
                "line": int(getattr(handler, "lineno", 0)),
                "kind": kind,
                "detail": "except: pass" if bare else "except ...: pass",
            })
    return found


def scan_paths(paths):
    results = []
    for path in iter_py(paths):
        items = scan_file(path)
        if items:
            results.append({
                "file": os.path.relpath(path, ROOT).replace("\\", "/"),
                "count": len(items),
                "items": items,
            })
    return results


def summarize(results):
    bare = sum(1 for r in results for i in r["items"] if i["kind"] == "bare")
    silent = sum(1 for r in results for i in r["items"]
                 if i["kind"] == "silent-pass")
    parse = sum(1 for r in results for i in r["items"]
                if i["kind"] == "parse-error")
    return {"files": len(results), "bare": bare, "silent_pass": silent,
            "parse_error": parse,
            "total": bare + silent + parse}


def load_baseline(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return data
    except Exception as exc:
        print("基线读不了：%s" % exc)
    return {}


def write_baseline(path, results, stats):
    files = {r["file"]: int(r["count"]) for r in results}
    data = {"summary": stats, "files": files,
            "note": "新增静默异常前先补日志；确有合理静默时再显式 --write-baseline"}
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print("基线已写入：%s" % path)


def compare_baseline(current, base):
    """按文件比较；返回新增点列表，空列表表示没有回退。"""
    base_files = base.get("files") or {}
    regressed = []
    for row in current:
        name = row["file"]
        old = int(base_files.get(name, 0))
        if int(row["count"]) > old:
            regressed.append((name, old, int(row["count"])))
    return regressed


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default="", help="把完整结果写到 JSON")
    ap.add_argument("--fail-over", type=int, default=-1,
                    help="静默点总数超过该值时返回 4（用于 CI 门禁）")
    ap.add_argument("--baseline", default=os.path.join(ROOT, "tools",
                                                       "exception_baseline.json"),
                    help="按文件比较静默点；传空字符串关闭")
    ap.add_argument("--write-baseline", action="store_true",
                    help="把当前结果写成基线（新增静默点需显式确认）")
    args = ap.parse_args(argv)
    targets = [os.path.join(ROOT, "pet"), os.path.join(ROOT, "tools"),
               os.path.join(ROOT, "tests")]
    results = scan_paths(targets)
    stats = summarize(results)
    print("扫描：pet / tools / tests")
    print("命中文件 %d 个；裸 except %d；except pass %d；解析失败 %d" %
          (stats["files"], stats["bare"], stats["silent_pass"],
           stats["parse_error"]))
    for row in sorted(results, key=lambda r: (-r["count"], r["file"]))[:15]:
        lines = ",".join(str(i["line"]) for i in row["items"][:12])
        print("  %-42s %3d 行：%s" % (row["file"], row["count"], lines))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump({"summary": stats, "files": results}, f,
                      ensure_ascii=False, indent=2)
        print("完整结果：%s" % args.json)
    if args.write_baseline:
        write_baseline(args.baseline, results, stats)
    elif args.baseline and os.path.exists(args.baseline):
        base = load_baseline(args.baseline)
        regressed = compare_baseline(results, base)
        if regressed:
            print("基线回退：以下文件静默点增加")
            for name, old, new in sorted(regressed):
                print("  %-42s %d -> %d" % (name, old, new))
            return 5
    if args.fail_over >= 0 and stats["total"] > args.fail_over:
        print("超过上限 %d，返回 4" % args.fail_over)
        return 4
    return 0


if __name__ == "__main__":
    sys.exit(main())
