# -*- coding: utf-8 -*-
"""聊天助手的云端调用：必须关思考、接口不认要退回、错误要说清 HTTP 码。"""
import io
import json
import os
import sys
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pet"))
import bubble_ui


class _Resp(object):
    def __init__(self, obj):
        self._data = json.dumps(obj, ensure_ascii=False).encode("utf-8")

    def read(self):
        return self._data

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _reply(text):
    return {"choices": [{"message": {"content": text}}]}


class _Soft(object):
    @staticmethod
    def log_exception(*a, **k):
        return None


class AssistLlmTest(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self._orig_open = urllib.request.urlopen
        bubble_ui.build({
            "CFG": {"api_base": "https://x.test/v2/chat/completions",
                    "api_key": "k-1", "api_model": "spark-x2.6-4b"},
            "BUILTIN_API_KEY": "builtin",
            "builtin_api_active": lambda: True,
            "resolve_model_id": lambda *a, **k: "spark-x2.6-4b",
            "softlog": _Soft(),
            "local_llm_once": lambda *a, **k: "",
        })

    def tearDown(self):
        urllib.request.urlopen = self._orig_open

    def _fake(self, handler):
        def _open(req, timeout=0):
            self.calls.append(json.loads(req.data.decode("utf-8")))
            return handler(len(self.calls) - 1)
        return _open

    def test_cloud_call_disables_thinking(self):
        bubble_ui.urllib.request.urlopen = self._fake(lambda i: _Resp(_reply('{"ok":1}')))
        out = bubble_ui._assist_llm_text("判断", "聊天记录", max_tokens=2000)
        self.assertEqual(out, '{"ok":1}')
        self.assertFalse(self.calls[0]["enable_thinking"])

    def test_400_retries_without_flag(self):
        def handler(i):
            if i == 0:
                raise urllib.error.HTTPError("https://x.test", 400, "Bad Request", {},
                                             io.BytesIO(b'{"code":10005}'))
            return _Resp(_reply('{"ok":1}'))
        bubble_ui.urllib.request.urlopen = self._fake(handler)
        self.assertEqual(bubble_ui._assist_llm_text("判断", "聊天记录"), '{"ok":1}')
        self.assertEqual(len(self.calls), 2)
        self.assertNotIn("enable_thinking", self.calls[1])

    def test_http_error_is_readable(self):
        def handler(i):
            raise urllib.error.HTTPError("https://x.test", 401, "Unauthorized", {},
                                         io.BytesIO(b'bad key'))
        bubble_ui.urllib.request.urlopen = self._fake(handler)
        with self.assertRaises(RuntimeError) as ctx:
            bubble_ui._assist_llm_text("判断", "聊天记录")
        self.assertIn("HTTP 401", str(ctx.exception))
        self.assertIn("bad key", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
