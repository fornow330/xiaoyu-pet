# -*- coding: utf-8 -*-
"""菜单、聊天窗与热键样式常量 —— 从小羽 main.py 抽出的模块级实现。

由 tools/extract_top_blocks2.py 生成；build(globals()) 负责双向注入：
调用时先用主文件当前全局填充本模块，再把本模块的导出名写回主文件。
"""

_EXPORTS = ('STYLE_MENU', 'STYLE_CHAT', 'STYLE_CHAT_DOMAIN', 'HOTKEY_ACTIONS')


def _seed(ns):
    for _k, _v in (ns or {}).items():
        if _k != "__builtins__":
            globals()[_k] = _v


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    ns.update({_n: globals()[_n] for _n in _EXPORTS})


STYLE_MENU = ("QMenu{background:#fffaf6;border:1px solid #e7cfc2;border-radius:10px;padding:6px;}"
              "QMenu::item{padding:7px 22px;border-radius:6px;color:#4a3c2e;}"
              "QMenu::item:selected{background:#f8dfd2;}")

STYLE_CHAT = """
QWidget#panel { background: transparent; }
QLabel#title { color: #5a4632; font-size: 14px; font-weight: 600; }
QTextBrowser { background: transparent; border: none; color: #443728; font-size: 13px; }
QLineEdit { background: rgba(255,255,255,190); border: 1px solid rgba(214,178,154,180);
            border-radius: 12px; padding: 6px 10px; color: #3f3327; font-size: 13px; }
QPushButton#send { background: #f3c7b6; border: none; border-radius: 12px; padding: 6px 14px;
                   color: #6b4130; font-size: 13px; }
QPushButton#send:hover { background: #efb8a2; }
QPushButton#close { background: transparent; border: none; color: #9a8471; font-size: 16px; }
QPushButton#close:hover { color: #d0705a; }
QPushButton#mini { background: rgba(255,255,255,120); border: 1px solid rgba(214,178,154,120);
                   border-radius: 9px; color: #7a5a45; font-size: 11px; padding: 2px 6px; }
QPushButton#mini:hover { background: rgba(255,255,255,220); }
QLabel#cost { color: #9a8471; font-size: 10px; }
"""

STYLE_CHAT_DOMAIN = """
QWidget#panel { background: transparent; }
QLabel#title { color: #bff2ff; font-size: 14px; font-weight: 600; letter-spacing: 2px; }
QTextBrowser { background: transparent; border: none; color: #d6eeff; font-size: 13px; }
QLineEdit { background: rgba(10,28,44,220); border: 1px solid rgba(90,210,240,110);
            border-radius: 12px; padding: 6px 10px; color: #dff8ff; font-size: 13px; }
QPushButton#send { background: rgba(46,150,180,210); border: none; border-radius: 12px;
                   padding: 6px 14px; color: #031018; font-size: 13px; font-weight: 600; }
QPushButton#send:hover { background: rgba(96,220,250,235); }
QPushButton#close { background: transparent; border: none; color: #6f9cae; font-size: 16px; }
QPushButton#close:hover { color: #7ef0ff; }
QPushButton#mini { background: rgba(20,55,75,190); border: 1px solid rgba(90,210,240,110);
            border-radius: 9px; color: #9fd8ea; font-size: 11px; padding: 2px 6px; }
QPushButton#mini:hover { background: rgba(40,110,140,220); }
QLabel#cost { color: #6f9cae; font-size: 10px; }
"""


HOTKEY_ACTIONS = [
    ("annot", "截图批注", "按一下就截整屏，拖框批注"),
    ("domain", "领域展开", "展开 / 收起领域，默认 Ctrl+L"),
]
