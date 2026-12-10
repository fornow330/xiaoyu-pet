# -*- coding: utf-8 -*-
"""llm_once：推理模型关思考、接口不认开关时退回、空正文加预算重问。"""
import io
import json
import os
import sys
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pet"))
import llm_client


class _Resp(object):
    def __init__(self, obj):
        self._data = json.dumps(obj, ensure_ascii=False).encode("utf-8")

    def read(self):
        return self._data

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _reply(text="", finish="stop", reasoning=0, tokens=10):
    choice = {"message": {"content": text}, "finish_reason": finish}
    usage = {"prompt_tokens": 10, "completion_tokens": tokens,
             "completion_tokens_details": {"reasoning_tokens": reasoning} if reasoning else {}}
    return {"choices": [choice], "usage": usage}


class _Soft(object):
    @staticmethod
    def log_exception(*a, **k):
        return None


class LlmThinkingTest(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.logs = []
        self._orig_open = urllib.request.urlopen
        llm_client.build({
            "CFG": {"api_base": "https://x.test/v2/chat/completions", "api_key": "k-1",
                    "api_model": "spark-x2.6-4b", "version": "test"},
            "BUILTIN_API_KEY": "builtin",
            "builtin_api_active": lambda: True,
            "save_cfg": lambda cfg: None,
            "log_action": lambda *a, **k: self.logs.append(a),
            "softlog": _Soft(),
            "cost_record": lambda *a, **k: None,
        })
        # 模型名核对不再走网络，直接返回原名
        self._orig_catalog = llm_client.model_catalog
        llm_client.model_catalog = lambda *a, **k: []

    def tearDown(self):
        urllib.request.urlopen = self._orig_open
        llm_client.model_catalog = self._orig_catalog

    def _fake_urlopen(self, handler, timeout=0):
        def _open(req, timeout=0):
            self.calls.append(json.loads(req.data.decode("utf-8")))
            return handler(len(self.calls) - 1)
        return _open

    def test_first_call_disables_thinking(self):
        urllib.request.urlopen = self._fake_urlopen(lambda i: _Resp(_reply("早安，主人。")))
        text = llm_client.llm_once("s", "u", max_tokens=260)
        self.assertEqual(text, "早安，主人。")
        self.assertEqual(self.calls[0]["enable_thinking"], False)

    def test_falls_back_when_endpoint_rejects_switch(self):
        def handler(i):
            if i == 0:
                raise urllib.error.HTTPError("u", 400, "bad", {}, io.BytesIO(b"unknown field"))
            return _Resp(_reply("直接答。"))
        urllib.request.urlopen = self._fake_urlopen(handler)
        text = llm_client.llm_once("s", "u", max_tokens=260)
        self.assertEqual(text, "直接答。")
        self.assertIn("enable_thinking", self.calls[0])
        self.assertNotIn("enable_thinking", self.calls[1])

    def test_empty_reasoning_retries_with_bigger_budget(self):
        def handler(i):
            if i == 0:
                return _Resp(_reply("", finish="length", reasoning=260, tokens=260))
            return _Resp(_reply("写好了。"))
        urllib.request.urlopen = self._fake_urlopen(handler)
        text = llm_client.llm_once("s", "u", max_tokens=260)
        self.assertEqual(text, "写好了。")
        self.assertEqual(len(self.calls), 2)
        self.assertGreaterEqual(self.calls[1]["max_tokens"], 1200)
        self.assertEqual(self.calls[1]["enable_thinking"], False)

    def test_other_http_errors_carry_status_and_body(self):
        def handler(i):
            raise urllib.error.HTTPError("u", 401, "unauthorized", {},
                                         io.BytesIO(b'{"code":10005,"message":"bad key"}'))
        urllib.request.urlopen = self._fake_urlopen(handler)
        with self.assertRaises(RuntimeError) as ctx:
            llm_client.llm_once("s", "u", max_tokens=260)
        self.assertIn("HTTP 401", str(ctx.exception))
        self.assertIn("bad key", str(ctx.exception))

    def test_both_empty_raises(self):
        urllib.request.urlopen = self._fake_urlopen(
            lambda i: _Resp(_reply("", finish="length", reasoning=999, tokens=999)))
        with self.assertRaises(RuntimeError):
            llm_client.llm_once("s", "u", max_tokens=260)
        self.assertEqual(len(self.calls), 2)


class DiaryCleanTest(unittest.TestCase):
    def test_strips_echoed_date_line(self):
        from pet_diary_store import clean_diary_text
        raw = "日期：2026-12-09\n今天陪主人画图纸，安安静静地过了一天。"
        self.assertEqual(clean_diary_text(raw), "今天陪主人画图纸，安安静静地过了一天。")

    def test_strips_inline_date_prefix(self):
        from pet_diary_store import clean_diary_text
        raw = "2026-12-09 今天陪主人改表格，傍晚一起散步。"
        self.assertEqual(clean_diary_text(raw), "今天陪主人改表格，傍晚一起散步。")

    def test_strips_date_with_de(self):
        from pet_diary_store import clean_diary_text
        raw = "2026年12月9日的傍晚，我跟着主人翻工程资料，安静地陪着。"
        self.assertEqual(clean_diary_text(raw), "傍晚，我跟着主人翻工程资料，安静地陪着。")

    def test_strips_chinese_date_header_line(self):
        from pet_diary_store import clean_diary_text
        raw = "2026年12月9日，今天的记录。\n上午陪着主人画图纸，下午一起改表格。"
        self.assertEqual(clean_diary_text(raw), "上午陪着主人画图纸，下午一起改表格。")


if __name__ == "__main__":
    unittest.main()
