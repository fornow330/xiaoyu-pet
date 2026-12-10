# -*- coding: utf-8 -*-
"""列出 pet/*.py 里 pyflakes 判为 undefined、但装配也没注入的名字。"""
import ast
import builtins
import os
import re
import subprocess
import sys

PET = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pet")
sys.path.insert(0, os.path.abspath(PET))

ns = {}
import pet_app_deps
pet_app_deps.publish(ns)
published = set(ns.keys())
extra = set(dir(builtins)) | {"__file__", "__name__", "__doc__", "__package__", "__spec__", "__loader__", "__builtins__"}

out = subprocess.run([sys.executable, "-m", "pyflakes", PET],
                     capture_output=True, text=True, encoding="utf-8")
pat = re.compile(r"pet\\([^:]+):(\d+):\d+: undefined name '([^']+)'")
bad = []
for line in out.stdout.splitlines():
    m = pat.search(line)
    if not m:
        continue
    f, ln, name = m.group(1), m.group(2), m.group(3)
    if name in published or name in extra:
        continue
    bad.append((f, int(ln), name))
for f, ln, name in bad:
    print("%s:%d %s" % (f, ln, name))
print("total=%d published=%d" % (len(bad), len(published)))
