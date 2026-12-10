# -*- coding: utf-8 -*-
"""第二轮：继续把 main.py 的模块级大块抽出去。

与 extract_top_blocks.py 同一套双向注入协议，只是这一轮的块更偏基础设施：
启动信息、资源包、配置、场景、输入、对话裁剪、Vosk、样式、崩溃钩子。
"""
import ast
import io
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PET = os.path.join(ROOT, "pet")
MAIN = os.path.join(PET, "main.py")

GROUPS = [
    ("pet_startup_info", 364, 389,
     "import os\nimport time\n\nimport startup_profile\n\n"
     "DATA_DIR = os.path.join(os.environ[\"APPDATA\"], \"XiaoyuPet\")\n",
     "窗口标题、版本、启动计时、崩溃新旧判断与亲密度档位"),
    ("pet_asset_pak", 391, 483,
     "import json\nimport os\nimport sys\n\nimport softlog\n\n"
     "APP_DIR = (os.path.dirname(os.path.abspath(sys.executable))\n"
     "           if getattr(sys, \"frozen\", False) else os.path.dirname(os.path.abspath(__file__)))\n"
     "DATA_DIR = os.path.join(os.environ[\"APPDATA\"], \"XiaoyuPet\")\n"
     "ASSET_DIR = os.path.join(APP_DIR, \"assets\")\n"
     "ASSET_PAK = os.path.join(APP_DIR, \"assets.pak\")\n"
     "TTS_DIR = os.path.join(DATA_DIR, \"tts\")\n",
     "加密资源包读取与素材 LRU"),
    ("pet_config_store", 486, 914,
     "import atexit\nimport datetime\nimport json\nimport os\nimport re\nimport shutil\n"
     "import threading\nimport time\n\n"
     "import config_migrate\nimport local_llm\nimport softlog\n\n"
     "DATA_DIR = os.path.join(os.environ[\"APPDATA\"], \"XiaoyuPet\")\n"
     "CFG_PATH = os.path.join(DATA_DIR, \"config.json\")\n"
     "STATE_PATH = os.path.join(DATA_DIR, \"state.json\")\n"
     "STATE_KEYS = frozenset({\n"
     "    \"diary_ai_last\", \"guide_seen\", \"life_groups_seen\", \"life_seen\",\n"
     "    \"life_seen_day\", \"life_last\", \"presence_history\", \"local_default_v2\",\n"
     "    \"startup_history\", \"startup_last\",\n"
     "    \"x\", \"y\", \"height\", \"pos_profiles\",\n"
     "})\n"
     "BUILTIN_API_BASE = \"https://maas-api.cn-huabei-1.xf-yun.com/v2/chat/completions\"\n"
     "BUILTIN_API_KEY = \"ak-8adf…（已移除）\"\n"
     "BUILTIN_API_MODEL = \"spark-x2.6\"\n"
     "BUILTIN_API_UNTIL = datetime.date(2026, 12, 1)\n\n\n"
     "def builtin_api_active():\n"
     "    return datetime.date.today() < BUILTIN_API_UNTIL\n",
     "默认配置、校验清洗、状态文件与防抖落盘"),
    ("pet_scene_cards", 925, 997, "", "场景卡片与一键工作流"),
    ("pet_win_input", 1000, 1014, "", "键盘按下键号读取"),
    ("pet_chat_history", 1109, 1117, "", "当前消息去重"),
    ("pet_vosk_model", 1124, 1169,
     "import os\nimport shutil\nimport sys\nimport tempfile\n\n"
     "APP_DIR = (os.path.dirname(os.path.abspath(sys.executable))\n"
     "           if getattr(sys, \"frozen\", False) else os.path.dirname(os.path.abspath(__file__)))\n",
     "Vosk 模型目录与加载缓存"),
    ("pet_ui_styles", 1174, 1216, "", "菜单、聊天窗与热键样式常量"),
    ("pet_crash_boot", 1307, 1343,
     "import sys\nimport threading\nimport time\nimport traceback\n\nimport softlog\n",
     "崩溃留痕与异常钩子"),
]


def collect_exports(source):
    tree = ast.parse(source)
    names = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.append(node.name)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    names.append(target.id)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.append(node.target.id)
    seen = set()
    ordered = []
    for n in names:
        if n not in seen and not n.startswith("__"):
            seen.add(n)
            ordered.append(n)
    return ordered


def main():
    shutil.copy2(MAIN, MAIN + ".bak_topblocks2")
    with io.open(MAIN, "r", encoding="utf-8") as f:
        lines = f.read().splitlines()
    modules = []
    for name, start, end, header, desc in sorted(GROUPS, key=lambda g: g[1], reverse=True):
        block = "\n".join(lines[start - 1:end]).rstrip("\n")
        exports = collect_exports(header + block)
        module = u'''# -*- coding: utf-8 -*-
"""%s —— 从小羽 main.py 抽出的模块级实现。

由 tools/extract_top_blocks2.py 生成；build(globals()) 负责双向注入：
调用时先用主文件当前全局填充本模块，再把本模块的导出名写回主文件。
"""
%s
_EXPORTS = %r


def _seed(ns):
    for _k, _v in ns.items():
        if _k != "__builtins__":
            globals()[_k] = _v


def build(ns):
    _seed(ns)
    ns.update({_n: globals()[_n] for _n in _EXPORTS})
''' % (desc, header, tuple(exports))
        with io.open(os.path.join(PET, name + ".py"), "w", encoding="utf-8") as f:
            f.write(module + "\n\n" + block + "\n")
        lines[start - 1:end] = [u"%s.build(globals())" % name]
        modules.append(name)
        print("extract %-20s lines %5d-%5d exports=%d" % (name, start, end, len(exports)))

    # OCR 子进程入口：原样缩进进函数，只有带 --ocr-worker* 参数才会执行
    ocr_start, ocr_end = 61, 192
    block = "\n".join(lines[ocr_start - 1:ocr_end]).rstrip("\n")
    body = "\n".join(("    " + ln) if ln.strip() else "" for ln in block.splitlines())
    ocr_module = u'''# -*- coding: utf-8 -*-
"""OCR 子进程入口：主进程不加载 onnxruntime，带参数时才进这里。"""

import json
import os
import sys
import threading

import softlog


def run_if_requested():
%s
''' % body
    with io.open(os.path.join(PET, "pet_ocr_worker.py"), "w", encoding="utf-8") as f:
        f.write(ocr_module + "\n")
    lines[ocr_start - 1:ocr_end] = ["pet_ocr_worker.run_if_requested()"]
    modules.append("pet_ocr_worker")
    print("extract %-20s lines %5d-%5d" % ("pet_ocr_worker", ocr_start, ocr_end))

    text = "\n".join(lines) + "\n"
    anchor = "import pet_cache_core\n"
    imports = "".join("import %s\n" % name for name in modules)
    text = text.replace(anchor, anchor + imports, 1)

    # 配置模块需要 VERSION / TUTOR_PLAN_PATH，才能在 load_cfg 里做迁移
    text = text.replace("CFG = load_cfg()\n",
                        "pet_config_store.build(globals())\nCFG = load_cfg()\n"
                        "pet_config_store.build(globals())\n", 1)
    with io.open(MAIN, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("main.py now %d lines" % len(text.splitlines()))


if __name__ == "__main__":
    main()
