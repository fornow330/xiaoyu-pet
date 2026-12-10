# -*- coding: utf-8 -*-
"""一键回归：编译 + 单测 + 静默异常门禁 + 纯逻辑模块静态检查。

UI 模块（chat_ui / settings_ui / ...）在 main 里被 exec 注入全局名字，
pyflakes 看不到这些名字，会刷满 undefined name，所以只检查不依赖注入的模块。

用法（工程根目录）：python tools\\check_all.py
"""
from __future__ import annotations

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

PURE_MODULES = [
    "pet/macros.py", "pet/ocr_bridge.py", "pet/tutor_core.py", "pet/local_llm.py",
    "pet/diagnostics.py", "pet/config_migrate.py", "pet/audio_level.py",
    "pet/desktop_ai.py", "pet/pet_controllers.py", "pet/anim_controller.py",
    "pet/softlog.py", "pet/update.py", "pet/startup_profile.py", "pet/sprites.py",
    "pet/presence.py", "pet/life.py", "pet/domain.py",
    "pet/privacy_guard.py", "pet/perf_probe.py", "pet/mcp_server.py",
    "pet/obs_live.py",
]

STEPS = [
    ("编译", [sys.executable, "-m", "compileall", "-q", "pet", "tests"]),
    ("单测", [sys.executable, "-m", "unittest", "discover", "-s", "tests"]),
    ("异常门禁", [sys.executable, "tools/audit_exceptions.py"]),
    ("静态检查", [sys.executable, "-m", "pyflakes"] + PURE_MODULES),
]


def run(name, cmd):
    print("\n== %s" % name)
    p = subprocess.run(cmd, cwd=ROOT)
    if p.returncode != 0:
        print("!! %s 失败（退出码 %d）" % (name, p.returncode))
        return False
    return True


def main():
    ok = True
    for name, cmd in STEPS:
        if not run(name, cmd):
            ok = False
            break
    print("\n全部通过" if ok else "\n有步骤失败，先看上面的输出")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
