# -*- coding: utf-8 -*-
"""从 pet/main.py 抽取一组 PetWindow 方法到独立 mixin 模块。

用法：python tools/extract_pet_mixin.py [--dry-run]
每组的起止方法名写死在 GROUPS 里；只处理连续的 4 空格缩进实例方法。
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PET = os.path.join(ROOT, "pet")
MAIN = os.path.join(PET, "main.py")
PY = r"D:\soft\Python313\python.exe"

GROUPS = [
    ("pet_entry_mixin", "PetEntryMixin", "PetWindow 的剩余窗口入口方法组（mixin）。\n\n从 main.py 拆出；设置、提示词、睡觉与提醒重置依赖由 build(globals()) 注入。",
     "open_chat", "LINE:(CostDialog, StickerDialog, DiaryDialog) = simple_dialogs.build(globals())"),
]


def find_def(lines, name):
    if name.startswith("EXACT:"):
        pat = "^" + re.escape(name[6:])
        for i, line in enumerate(lines):
            if re.match(pat, line):
                return i
        raise SystemExit("找不到方法：%s" % name)
    for i, line in enumerate(lines):
        if re.match(r"^    def %s\(" % re.escape(name), line):
            return i
    raise SystemExit("找不到方法：%s" % name)


def find_boundary(lines, marker, after):
    if marker.startswith("LINE:"):
        pat = "^%s" % re.escape(marker[5:])
    elif marker.startswith("TOPDEF:"):
        pat = r"^def %s\(" % re.escape(marker[7:])
    elif marker.startswith("def "):
        pat = r"^def %s\(" % re.escape(marker[4:])
    else:
        pat = r"^    def %s\(" % re.escape(marker)
    for i in range(after, len(lines)):
        if re.match(pat, lines[i]):
            return i
    raise SystemExit("找不到边界：%s" % marker)


def extract(lines, mod, cls, doc, start, nxt):
    s = find_def(lines, start)
    # 起始方法的装饰器（如 @property）必须跟方法一起走，不能留在主文件
    while s > 0 and lines[s - 1].strip().startswith("@"):
        s -= 1
    e = find_boundary(lines, nxt, s + 1)
    # 边界方法若有装饰器，装饰器属于下一个方法，不能卷进当前模块
    while e > s and lines[e - 1].lstrip().startswith("@"):
        e -= 1
    # 连续缩进的注释块一起带走
    while s > 0 and lines[s - 1].strip().startswith("#") and lines[s - 1].startswith("    "):
        s -= 1
    body = [line.rstrip("\n") for line in lines[s:e]]
    while body and not body[-1].strip():
        body.pop()
    header = [
        "# -*- coding: utf-8 -*-",
        '"""%s"""' % doc,
        "from __future__ import annotations",
        "",
        "",
        "def _seed(ns):",
        "    g = globals()",
        "    for k, v in ns.items():",
        '        if k.startswith("__"):',
        "            continue",
        "        g[k] = v",
        "",
        "",
        "class %s:" % cls,
    ]
    footer = ["", "", "def build(ns):", "    _seed(ns)", "    return %s" % cls]
    module_text = "\n".join(header + body + footer) + "\n"
    with open(os.path.join(PET, mod + ".py"), "w", encoding="utf-8", newline="\n") as f:
        f.write(module_text)
    new_lines = lines[:s] + [""] + lines[e:]
    return new_lines, s, e


def wire(lines, mod, cls):
    text = "".join(lines)
    if "import %s" % mod not in text:
        anchor = "from pet_voice_mixin import PetVoiceMixin\n"
        if anchor not in text:
            raise SystemExit("缺少导入锚点")
        text = text.replace(
            anchor, anchor + "import %s\nfrom %s import %s\n" % (mod, mod, cls), 1)
    text = re.sub(
        r"class PetWindow\(([^)]*), QWidget\):",
        lambda m: "class PetWindow(%s, %s, QWidget):" % (m.group(1), cls),
        text, count=1)
    banchor = "pet_voice_mixin.build(globals())\n"
    if banchor not in text:
        raise SystemExit("缺少绑定锚点")
    if "%s.build(globals())" % mod not in text:
        text = text.replace(banchor, banchor + "%s.build(globals())\n" % mod, 1)
    return text.splitlines(keepends=True)


def main():
    dry = "--dry-run" in sys.argv
    with open(MAIN, encoding="utf-8") as f:
        lines = f.readlines()
    if not dry:
        shutil.copy2(MAIN, MAIN + ".bak_entry")
    for mod, cls, doc, start, nxt in GROUPS:
        lines, s, e = extract(lines, mod, cls, doc, start, nxt)
        lines = wire(lines, mod, cls)
        if dry:
            print("%-22s %5d..%-5d cut=%d" % (mod, s + 1, e, e - s))
            continue
        with open(MAIN, "w", encoding="utf-8", newline="\n") as f:
            f.writelines(lines)
        r = subprocess.run([PY, "-m", "py_compile", MAIN,
                            os.path.join(PET, mod + ".py")],
                           capture_output=True, text=True)
        if r.returncode:
            print("FAIL", mod, r.stdout, r.stderr)
            return 1
        print("OK", mod, "main=%d" % len(lines))
    if not dry:
        print("done main=%d lines=%d" % (len(lines), sum(1 for _ in open(MAIN, encoding="utf-8"))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
