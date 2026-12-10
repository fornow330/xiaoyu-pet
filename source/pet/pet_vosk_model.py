# -*- coding: utf-8 -*-
"""Vosk 模型目录与加载缓存 —— 从小羽 main.py 抽出的模块级实现。

由 tools/extract_top_blocks2.py 生成；build(globals()) 负责双向注入：
调用时先用主文件当前全局填充本模块，再把本模块的导出名写回主文件。
"""
import os
import shutil
import sys
import tempfile

APP_DIR = (os.path.dirname(os.path.abspath(sys.executable))
           if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__)))

_EXPORTS = ('APP_DIR', 'MODEL_DIR', '_VOSK_MODELS', '_ascii_model_dir', '_load_vosk_model')


def _seed(ns):
    for _k, _v in (ns or {}).items():
        if _k != "__builtins__":
            globals()[_k] = _v


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    ns.update({_n: globals()[_n] for _n in _EXPORTS})


# ----------------------------------------------------------------- 语音陪聊（麦克风 → 文字）
MODEL_DIR = os.path.join(APP_DIR, "models")




_VOSK_MODELS = {}


def _ascii_model_dir(src):
    """Vosk 的 Windows 后端打不开带中文的路径，含非 ASCII 字符时复制到英文缓存目录。"""
    if not src or all(ord(ch) < 128 for ch in src):
        return src
    roots = [
        os.path.join(os.environ.get("LOCALAPPDATA", ""), "XiaoyuPet", "models"),
        os.path.join(os.environ.get("PROGRAMDATA", r"C:\ProgramData"), "XiaoyuPet", "models"),
        os.path.join(tempfile.gettempdir(), "XiaoyuPet", "models"),
    ]
    root = next((r for r in roots if r and all(ord(ch) < 128 for ch in r)), roots[0])
    dst = os.path.join(root, os.path.basename(src.rstrip("\\/")))
    marker = os.path.join(dst, ".staged")
    if os.path.isdir(dst) and os.path.exists(marker):
        return dst
    try:
        if os.path.isdir(dst):
            shutil.rmtree(dst)
        os.makedirs(root, exist_ok=True)
        shutil.copytree(src, dst)
        with open(marker, "w", encoding="utf-8") as f:
            f.write(src)
        return dst
    except Exception:
        return src


def _load_vosk_model(vosk, path):
    """模型加载要 200~500ms，缓存住别每次都说一句就重载。"""
    if path in _VOSK_MODELS:
        return _VOSK_MODELS[path]
    try:
        m = vosk.Model(path)
    except Exception:
        m = None
    _VOSK_MODELS[path] = m
    return m
