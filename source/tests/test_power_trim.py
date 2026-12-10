# -*- coding: utf-8 -*-
"""深睡整理：该清时清、醒着不动、半小时内不重复。"""
import time
import types
import unittest
from unittest import mock

import pet_power_mixin as ppm


def _dummy(stage="sleep"):
    d = types.SimpleNamespace()
    d._power_stage = stage
    d._last_cache_trim = 0.0
    d._person_cache = {i: i for i in range(30)}
    d._drawn_box_cache = {i: i for i in range(10)}
    d._tint_cache = {i: i for i in range(20)}
    d._domain_glow_cache = {i: i for i in range(20)}
    return d


class TrimIdleCachesTest(unittest.TestCase):
    def test_sleep_clears_caches_and_logs(self):
        d = _dummy("sleep")
        with mock.patch.object(ppm, "_act") as act:
            ppm.PetPowerMixin._trim_idle_caches(d)
        self.assertEqual(d._person_cache, {})
        self.assertEqual(d._drawn_box_cache, {})
        self.assertEqual(d._tint_cache, {})
        self.assertEqual(d._domain_glow_cache, {})
        self.assertGreater(d._last_cache_trim, 0.0)
        self.assertTrue(act.called)
        self.assertIn("清", str(act.call_args))

    def test_awake_keeps_caches(self):
        d = _dummy("awake")
        before = dict(d._person_cache)
        ppm.PetPowerMixin._trim_idle_caches(d)
        self.assertEqual(d._person_cache, before)
        self.assertEqual(d._last_cache_trim, 0.0)

    def test_throttled_within_half_hour(self):
        d = _dummy("sleep")
        d._last_cache_trim = time.time()
        before = dict(d._tint_cache)
        ppm.PetPowerMixin._trim_idle_caches(d)
        self.assertEqual(d._tint_cache, before)

    def test_small_caches_left_alone(self):
        d = _dummy("sleep")
        d._person_cache = {1: 1, 2: 2}
        ppm.PetPowerMixin._trim_idle_caches(d)
        self.assertEqual(d._person_cache, {1: 1, 2: 2})


if __name__ == "__main__":
    unittest.main()
