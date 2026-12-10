# -*- coding: utf-8 -*-
"""模型名对齐的离线单测：不联网，只验证匹配规则。"""
import unittest

import llm_client


class ModelResolveTest(unittest.TestCase):

    def setUp(self):
        self._old = llm_client.model_catalog
        llm_client.model_catalog = lambda base, key, timeout=8, ttl=600: ["spark-x2.6-4b"]

    def tearDown(self):
        llm_client.model_catalog = self._old

    def test_version_suffix_is_trimmed(self):
        self.assertEqual(
            llm_client.resolve_model_id("https://x/v2/chat/completions", "k", "spark-x2.6-4B-12.31"),
            "spark-x2.6-4b")

    def test_case_insensitive(self):
        self.assertEqual(
            llm_client.resolve_model_id("https://x/v2/chat/completions", "k", "SPARK-x2.6-4b"),
            "spark-x2.6-4b")

    def test_exact_kept(self):
        self.assertEqual(
            llm_client.resolve_model_id("https://x/v2/chat/completions", "k", "spark-x2.6-4b"),
            "spark-x2.6-4b")

    def test_catalog_url_strips_endpoint(self):
        self.assertEqual(
            llm_client._catalog_url("https://x/v2/chat/completions"),
            "https://x/v2/models")

    def test_unknown_model_kept_when_no_catalog(self):
        llm_client.model_catalog = lambda base, key, timeout=8, ttl=600: []
        self.assertEqual(
            llm_client.resolve_model_id("https://x/v1/chat/completions", "k", "foo-1.0"),
            "foo")


if __name__ == "__main__":
    unittest.main()
