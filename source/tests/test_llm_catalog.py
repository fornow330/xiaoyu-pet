# -*- coding: utf-8 -*-
"""model_catalog：拉失败只短缓存、拉成功长缓存，别让一次抖动关掉模型名校正。"""
import inspect
import json
import os
import sys
import unittest
import urllib.request
from unittest import mock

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


class _Soft(object):
    @staticmethod
    def log_exception(*a, **k):
        return None


class ModelCatalogCacheTest(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self._orig_open = urllib.request.urlopen
        self._orig_soft = getattr(llm_client, "softlog", None)
        llm_client.softlog = _Soft()
        llm_client._MODEL_CATALOG_CACHE.clear()
        llm_client._MODEL_ALIAS_CACHE.clear()

    def tearDown(self):
        urllib.request.urlopen = self._orig_open
        llm_client.softlog = self._orig_soft
        llm_client._MODEL_CATALOG_CACHE.clear()
        llm_client._MODEL_ALIAS_CACHE.clear()

    def _fail(self, timeout=0):
        def _open(req, timeout=0):
            self.calls.append(1)
            raise OSError("offline")
        return _open

    def _ok(self, ids):
        def _open(req, timeout=0):
            self.calls.append(1)
            return _Resp({"data": [{"id": i} for i in ids]})
        return _open

    def _age(self, url, seconds):
        stamp, ids = llm_client._MODEL_CATALOG_CACHE[url]
        llm_client._MODEL_CATALOG_CACHE[url] = (stamp - seconds, ids)

    def test_timeout_is_short_for_first_chat(self):
        self.assertLessEqual(inspect.signature(llm_client.model_catalog).parameters["timeout"].default, 4)

    def test_failure_is_retried_after_one_minute(self):
        url = llm_client._catalog_url("https://x.test/v2/chat/completions")
        urllib.request.urlopen = self._fail()
        self.assertEqual(llm_client.model_catalog("https://x.test/v2/chat/completions", "k"), [])
        self.assertEqual(len(self.calls), 1)
        self._age(url, 30)                       # 失败后 30 秒：仍用空缓存，不再打网络
        llm_client.model_catalog("https://x.test/v2/chat/completions", "k")
        self.assertEqual(len(self.calls), 1)
        self._age(url, 175)                      # 累计 2 分多：空结果不再压十分钟
        llm_client.model_catalog("https://x.test/v2/chat/completions", "k")
        self.assertEqual(len(self.calls), 2)

    def test_success_kept_for_ten_minutes(self):
        url = llm_client._catalog_url("https://x.test/v2/chat/completions")
        urllib.request.urlopen = self._ok(["spark-x2.6-4b"])
        self.assertEqual(llm_client.model_catalog("https://x.test/v2/chat/completions", "k"),
                         ["spark-x2.6-4b"])
        self._age(url, 180)
        llm_client.model_catalog("https://x.test/v2/chat/completions", "k")
        self.assertEqual(len(self.calls), 1)
        self._age(url, 700)
        llm_client.model_catalog("https://x.test/v2/chat/completions", "k")
        self.assertEqual(len(self.calls), 2)

    def test_resolved_model_alias_is_reused(self):
        """模型名核对过一次就记住：同一进程里后续聊天不再打 /models。"""
        with mock.patch.object(llm_client, "model_catalog",
                               return_value=["spark-x2.6-4b"]) as catalog:
            self.assertEqual(llm_client.resolve_model_id(
                "https://x.test/v2/chat/completions", "k", "spark-x2.6-4B-12.31"),
                "spark-x2.6-4b")
            self.assertEqual(catalog.call_count, 1)
            self.assertEqual(llm_client.resolve_model_id(
                "https://x.test/v2/chat/completions", "k", "spark-x2.6-4B-12.31"),
                "spark-x2.6-4b")
            self.assertEqual(catalog.call_count, 1)

    def test_failed_catalog_not_cached_as_alias(self):
        """第一次拉不到列表时不能把兜底名记住，否则网络恢复后还要错六小时。"""
        with mock.patch.object(llm_client, "model_catalog",
                               side_effect=[[], ["spark-x2.6-4b"]]) as catalog:
            self.assertEqual(llm_client.resolve_model_id(
                "https://x.test/v2/chat/completions", "k", "spark-x2.6-4B-12.31"),
                "spark-x2.6-4B")
            self.assertEqual(llm_client.resolve_model_id(
                "https://x.test/v2/chat/completions", "k", "spark-x2.6-4B-12.31"),
                "spark-x2.6-4b")
            self.assertEqual(catalog.call_count, 2)


if __name__ == "__main__":
    unittest.main()
