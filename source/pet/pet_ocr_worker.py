# -*- coding: utf-8 -*-
"""OCR 子进程入口：主进程不加载 onnxruntime，带参数时才进这里。"""

import json
import os
import sys
import threading

import softlog


def run_if_requested():
    # OCR 走独立子进程：主进程不再把 onnxruntime 拖进 Qt，启动更快，也不会因为
    # onnxruntime/Qt 同进程冲突整只桌宠崩掉。父进程通过 --ocr-worker 唤起本文件。
    if "--ocr-worker" in sys.argv or "--ocr-worker-serve" in sys.argv:
        # 小进程只跑一张图，别让 OpenBLAS 开一堆线程把内存顶爆。
        for _k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS",
                   "NUMEXPR_NUM_THREADS"):
            os.environ.setdefault(_k, "1")

    if "--ocr-worker" in sys.argv:
        _ocr_arg = sys.argv[sys.argv.index("--ocr-worker") + 1:] or []
        try:
            import contextlib
            import io
            import numpy as _np
            from PIL import Image
            try:
                import rapidocr_onnxruntime as _ocr_mod
                _Engine = _ocr_mod.RapidOCR
            except Exception as _e:
                print(json.dumps({"ok": False, "error": "rapidocr missing: %s" % _e},
                                 ensure_ascii=False))
                sys.exit(0)
            _path = _ocr_arg[0] if _ocr_arg else ""
            _max_w = int(_ocr_arg[1]) if len(_ocr_arg) > 1 else 1100
            _img = Image.open(_path).convert("RGB")
            if _max_w > 0 and _img.width > _max_w:
                _img = _img.resize((_max_w, max(1, int(_img.height * _max_w / _img.width))))
            _arr = _np.ascontiguousarray(_np.array(_img))
            with contextlib.redirect_stdout(io.StringIO()), \
                    contextlib.redirect_stderr(io.StringIO()):
                _engine = _Engine()
                _res, _cost = _engine(_arr)
            _items = []
            for _it in (_res or []):
                try:
                    if len(_it) < 3:
                        continue
                    _box, _txt, _score = _it[0], str(_it[1]).strip(), float(_it[2])
                    _y = float(_box[0][1]) if _box else 0.0
                    _items.append({"text": _txt, "score": _score, "y": _y})
                except Exception:
                    continue
            print(json.dumps({"ok": True, "items": _items}, ensure_ascii=False))
        except Exception as _e:
            print(json.dumps({"ok": False, "error": type(_e).__name__ + ": " + str(_e)[:120]},
                             ensure_ascii=False))
        sys.exit(0)

    # 常驻 OCR worker：引擎只初始化一次，父进程连续截图/QQ 监听不用反复冷启动。
    # 空闲 90 秒自动退出，避免一直占内存；协议是一行一个 JSON 请求/响应。
    if "--ocr-worker-serve" in sys.argv:
        try:
            import contextlib
            import io
            import numpy as _np
            from PIL import Image
            try:
                import rapidocr_onnxruntime as _ocr_mod
                _Engine = _ocr_mod.RapidOCR
            except Exception as _e:
                print(json.dumps({"ok": False, "error": "rapidocr missing: %s" % _e},
                                 ensure_ascii=False), flush=True)
                sys.exit(0)

            with contextlib.redirect_stdout(io.StringIO()), \
                    contextlib.redirect_stderr(io.StringIO()):
                _engine = _Engine()

            _idle_timer = [None]

            def _ocr_once(_path, _max_w):
                _img = Image.open(_path).convert("RGB")
                if _max_w > 0 and _img.width > _max_w:
                    _img = _img.resize((_max_w, max(1, int(_img.height * _max_w / _img.width))))
                _arr = _np.ascontiguousarray(_np.array(_img))
                with contextlib.redirect_stdout(io.StringIO()), \
                        contextlib.redirect_stderr(io.StringIO()):
                    _res, _cost = _engine(_arr)
                _items = []
                for _it in (_res or []):
                    try:
                        if len(_it) < 3:
                            continue
                        _box, _txt, _score = _it[0], str(_it[1]).strip(), float(_it[2])
                        _y = float(_box[0][1]) if _box else 0.0
                        _items.append({"text": _txt, "score": _score, "y": _y})
                    except Exception:
                        continue
                return _items

            def _arm_idle():
                try:
                    if _idle_timer[0] is not None:
                        _idle_timer[0].cancel()
                except Exception:
                    softlog.log_exception('main._arm_idle@177', gap=60)
                    pass
                _t = threading.Timer(600.0, lambda: os._exit(0))     # 空闲 10 分钟释放内存
                _t.daemon = True
                _t.start()
                _idle_timer[0] = _t

            # 常驻 OCR worker 空闲 10 分钟才退出：presence 默认 90~120 秒一次，
            # 原来 90 秒就退，等于每次识别都重新加载一遍模型。
            _arm_idle()
            while True:
                _line = sys.stdin.readline()
                if not _line:
                    break
                _line = _line.strip()
                if not _line:
                    continue
                # 处理请求期间不能留着上一轮的空闲自杀计时器：
                # 一次慢 OCR 拖过 10 分钟会被它中途 os._exit 掉，父进程只拿到半个 JSON。
                try:
                    if _idle_timer[0] is not None:
                        _idle_timer[0].cancel()
                        _idle_timer[0] = None
                except Exception:
                    softlog.log_exception('main._ocr_worker.cancel_idle', gap=60)
                try:
                    _req = json.loads(_line)
                    _items = _ocr_once(str(_req.get("path") or ""),
                                       int(_req.get("max_width") or 1100))
                    print(json.dumps({"ok": True, "items": _items}, ensure_ascii=False),
                          flush=True)
                except Exception as _e:
                    print(json.dumps({"ok": False,
                                      "error": type(_e).__name__ + ": " + str(_e)[:120]},
                                     ensure_ascii=False), flush=True)
                _arm_idle()
        except Exception as _e:
            try:
                print(json.dumps({"ok": False,
                                  "error": type(_e).__name__ + ": " + str(_e)[:120]},
                                 ensure_ascii=False), flush=True)
            except Exception:
                softlog.log_exception('main.<module>@210', gap=60)
                pass
        sys.exit(0)

