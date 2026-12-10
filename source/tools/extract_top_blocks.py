# -*- coding: utf-8 -*-
"""把 main.py 里连续的模块级代码块抽成独立模块，并在原位置注入回主文件。

只用行区间（按当前文件、自下而上处理，避免前面的行号漂移），适合已经
稳定下来的大段模块级函数/常量，和 extract_pet_mixin.py 的类方法拆分互补。
"""
import ast
import io
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PET = os.path.join(ROOT, "pet")
MAIN = os.path.join(PET, "main.py")

# (模块名, 起始行, 结束行, 额外导入头, 中文说明)
GROUPS = [
    ("pet_cache_core", 48, 83, "import softlog\n", "通用 LRU 缓存工具"),
    ("pet_tts_cache", 388, 541,
     "import json\nimport os\nimport threading\nimport time\n\nimport softlog\n\n"
     "DATA_DIR = os.path.join(os.environ[\"APPDATA\"], \"XiaoyuPet\")\n"
     "TTS_DIR = os.path.join(DATA_DIR, \"tts\")\n",
     "TTS 磁盘缓存索引与清理"),
    ("pet_app_status", 1095, 1163, "import datetime\nimport time\n", "成本提示、模型状态与成果记录"),
    ("pet_logging_core", 1166, 1558,
     "import json\nimport os\nimport queue\nimport re\nimport threading\nimport time\nimport traceback\n\n"
     "import softlog\n\n"
     "DATA_DIR = os.path.join(os.environ[\"APPDATA\"], \"XiaoyuPet\")\n",
     "日志、流程号与脱敏"),
    ("pet_diary_store", 1655, 1822,
     "import datetime\nimport json\nimport os\nimport threading\n\n"
     "from PyQt5.QtCore import QThread\n\n"
     "import softlog\n\n"
     "DATA_DIR = os.path.join(os.environ[\"APPDATA\"], \"XiaoyuPet\")\n",
     "日记读写与 AI 日记"),
    ("pet_tutor_helpers", 1824, 1904,
     "import os\n\nimport tutor_core\n\n"
     "DATA_DIR = os.path.join(os.environ[\"APPDATA\"], \"XiaoyuPet\")\n",
     "私教计划存储包装"),
    ("pet_prompt_specs", 1950, 2010, "", "默认提示词规格"),
    ("pet_ui_metrics", 2013, 2041, "", "分辨率适配与对话框尺寸"),
    ("pet_persona_data", 2068, 2137, "", "本地人格话术"),
    ("pet_system_state", 2267, 2316, "import ctypes\nimport os\n", "系统音量与亮度状态"),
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
    shutil.copy2(MAIN, MAIN + ".bak_topblocks")
    with io.open(MAIN, "r", encoding="utf-8") as f:
        text = f.read()
    lines = text.splitlines()
    modules = []
    for name, start, end, header, desc in sorted(GROUPS, key=lambda g: g[1], reverse=True):
        block = "\n".join(lines[start - 1:end]).rstrip("\n")
        exports = collect_exports(header + block)
        module = u'''# -*- coding: utf-8 -*-
"""%s —— 从小羽 main.py 抽出的模块级实现。

由 tools/extract_top_blocks.py 生成；build(globals()) 负责双向注入：
调用时先用主文件当前全局填充本模块，再把本模块的导出名写回主文件，
所以拆分前后调用点、依赖关系保持不变。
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
        replacement = [u"%s.build(globals())" % name]
        lines[start - 1:end] = replacement
        modules.append((name, exports))
        print("extract %-20s lines %5d-%5d exports=%d" % (name, start, end, len(exports)))

    text = "\n".join(lines) + "\n"
    # 顶层导入：放在 webbrowser 之后，保持 PEP8 顺序
    anchor = "import webbrowser\n"
    imports = "".join("import %s\n" % name for name, _ in modules)
    text = text.replace(anchor, anchor + imports, 1)

    # 晚绑定：CFG 等后定义的全局再灌一次，保证运行期依赖完整
    marker = "PetMacroMixin = pet_macro_mixin.build(globals())"
    reseed = "".join("%s.build(globals())\n" % name for name, _ in modules)
    text = text.replace(marker, "# 模块级拆分后的晚绑定：补齐 CFG 等后定义全局\n" + reseed + "\n" + marker, 1)

    with io.open(MAIN, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("main.py now %d lines" % len(text.splitlines()))


if __name__ == "__main__":
    main()
