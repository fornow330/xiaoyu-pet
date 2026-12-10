# -*- coding: utf-8 -*-
"""无 GUI 的核心回归：私教、配置迁移、诊断包、更新暂存。

运行：
    D:\\soft\\Python313\\python.exe -m unittest discover -s tests -v
"""
import base64
import datetime
import hashlib
import http.server
import json
import os
import shutil
import socketserver
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pet"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import config_migrate  # noqa: E402
import diagnostics  # noqa: E402
import hotkeys  # noqa: E402
import ocr_bridge  # noqa: E402
import local_llm  # noqa: E402
import tutor_core  # noqa: E402
import extras  # noqa: E402
import pet_ai_tools_mixin  # noqa: E402
import pet_config_store  # noqa: E402
import pet_focus_mixin  # noqa: E402
import update  # noqa: E402
import build_release  # noqa: E402
import cleanup_workspace  # noqa: E402
import audit_exceptions  # noqa: E402
import audio_level  # noqa: E402
import pet_controllers  # noqa: E402
import desktop_ai  # noqa: E402
import presence  # noqa: E402
import life  # noqa: E402
import sprites  # noqa: E402
import startup_profile  # noqa: E402
import softlog  # noqa: E402
import voice  # noqa: E402
import macros  # noqa: E402


class HotkeySuggestTest(unittest.TestCase):
    def test_skips_used_and_probes_candidates(self):
        calls = []

        def checker(bindings):
            calls.append(bindings[0][1])
            return {"annot": bindings[0][1] != "Ctrl+Alt+Q"}

        got = hotkeys.suggest_hotkey("annot", {"Ctrl+Alt+Q"}, checker)
        self.assertEqual(got, "Ctrl+Alt+W")
        self.assertEqual(calls[0], "Ctrl+Alt+W")

    def test_returns_empty_when_no_candidate(self):
        self.assertEqual(
            hotkeys.suggest_hotkey("annot", set(), lambda bindings: {"annot": False}), "")


class ReleaseToolTest(unittest.TestCase):
    def test_bump_and_read_version(self):
        self.assertEqual(build_release.bump("0.0.12"), "0.0.13")
        self.assertEqual(build_release.bump("1.2"), "1.2.1")
        self.assertRegex(build_release.read_version(), r"^[0-9]+\.[0-9]+\.[0-9]+$")

    def test_cleanup_never_targets_source_or_appdata(self):
        for kind, path in cleanup_workspace.plan():
            self.assertTrue(os.path.abspath(path).startswith(ROOT), (kind, path))
            rel = os.path.relpath(path, ROOT).replace("\\", "/")
            self.assertFalse(rel.startswith("pet/"), rel)
            self.assertNotIn("models/llm", rel)

    def test_size_gate_and_manifest(self):
        tmp = tempfile.mkdtemp(prefix="xy_gate_")
        try:
            dist = os.path.join(tmp, "dist")
            os.makedirs(dist)
            for i in range(3):
                with open(os.path.join(dist, "f%d.bin" % i), "wb") as f:
                    f.write(b"x" * 1024)
            zpath = os.path.join(tmp, "pkg.zip")
            with open(zpath, "wb") as f:
                f.write(b"z" * 4096)
            ok = build_release.check_limits(dist, zpath, 1.0, 5)
            self.assertEqual(ok["files"], 3)
            self.assertFalse(ok["problems"])
            bad = build_release.check_limits(dist, zpath, 0.001, 2)
            self.assertTrue(bad["problems"])
            manifest, data = build_release.write_manifest(zpath, "9.9.9", ok)
            self.assertTrue(os.path.isfile(manifest))
            self.assertEqual(data["version"], "9.9.9")
            self.assertEqual(len(data["sha256"]), 64)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_exception_audit_finds_bare_and_silent(self):
        tmp = tempfile.mkdtemp(prefix="xy_audit_")
        try:
            path = os.path.join(tmp, "sample.py")
            with open(path, "w", encoding="utf-8") as f:
                f.write("try:\n    x = 1\nexcept:\n    pass\n"
                        "try:\n    y = 2\nexcept Exception:\n    pass\n")
            items = audit_exceptions.scan_file(path)
            kinds = sorted(i["kind"] for i in items)
            self.assertEqual(kinds, ["bare", "silent-pass"])
            out = os.path.join(tmp, "audit.json")
            self.assertEqual(audit_exceptions.main(["--json", out]), 0)
            self.assertTrue(os.path.isfile(out))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class TutorStoreTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="xy_tutor_")
        self.store = tutor_core.TutorStore(self.dir)

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_clear_removes_active_and_runtime_copy(self):
        plan = {"days": 2, "items": [{"day": 1, "tasks": ["a"]},
                                    {"day": 2, "tasks": ["b"]}]}
        self.assertTrue(self.store.save(plan))
        self.assertTrue(self.store.save(plan))   # 第二次写入才会生成 .bak1
        self.assertTrue(os.path.exists(self.store.bak_path))
        self.assertTrue(self.store.archive_current())
        self.assertTrue(self.store.clear())
        self.assertEqual(self.store.load(), {})
        self.assertFalse(os.path.exists(self.store.bak_path))
        self.assertTrue(os.path.exists(self.store.prev_path))

    def test_missing_main_does_not_fall_back_to_bak(self):
        plan = {"days": 1, "items": [{"day": 1, "tasks": ["a"]}]}
        self.store.save(plan)
        self.store.save(plan)
        self.assertTrue(os.path.exists(self.store.bak_path))
        os.remove(self.store.plan_path)
        self.assertEqual(self.store.load(), {},
                         "主计划被清除时不应从 .bak1 复活旧计划")

    def test_restore_prev_after_clear(self):
        plan = {"days": 1, "items": [{"day": 1, "tasks": ["a"]}]}
        self.store.save(plan)
        self.assertTrue(self.store.archive_current())
        self.assertTrue(self.store.clear())
        restored = self.store.restore_prev()
        self.assertEqual(len(restored.get("items") or []), 1)

    def test_parse_plan_and_progress(self):
        text = ('[{"day":1,"title":"基础","tasks":["学习：学习构图","自测：提问"]},'
                '{"day":2,"title":"练习","tasks":["画一张"]}]')
        plan = tutor_core.parse_plan(text, 2, "绘画", "入门", 30)
        self.assertTrue(tutor_core.plan_ok(plan))
        self.assertEqual(plan["items"][0]["tasks"],
                         ["学习：构图", "自测："])

    def test_parse_plan_survives_bad_day_value(self):
        text = ('[{"day":"Day 1","title":"基础","tasks":["学一点"]},'
                '{"day":2,"title":"练习","tasks":["画一张"]}]')
        plan = tutor_core.parse_plan(text, 2, "绘画", "入门", 30)
        self.assertTrue(tutor_core.plan_ok(plan))
        self.assertEqual([it["day"] for it in plan["items"]], [1, 2])

    def test_completion_is_capped_at_100(self):
        plan = {"items": [{"day": 1, "tasks": ["a", "b"]}],
                "done": {"2026-01-01": [0, 1, 9]}}
        total, done, pct = tutor_core.completion(plan)
        self.assertEqual(total, 2)
        self.assertEqual(done, 3)
        self.assertEqual(pct, 100)


class ConfigMigrateTest(unittest.TestCase):
    def test_old_config_gets_new_keys_and_tutor_flag(self):
        cfg = {"config_version": 2}
        changed = config_migrate.migrate(cfg, "0.0.13", has_tutor_plan=True)
        self.assertTrue(changed)
        self.assertEqual(cfg["config_version"], 3)
        self.assertTrue(cfg["tutor_plan_inherited"])
        self.assertTrue(cfg["install_id"])
        self.assertEqual(cfg["first_run_version"], "0.0.13")

    def test_old_config_without_plan_does_not_claim_plan(self):
        cfg = {"config_version": 2}
        config_migrate.migrate(cfg, "0.0.13", has_tutor_plan=False)
        self.assertNotIn("tutor_plan_inherited", cfg)
        self.assertNotIn("私教计划", cfg.get("upgrade_notice", ""))

    def test_new_config_idempotent(self):
        cfg = {"config_version": 3}
        config_migrate.migrate(cfg, "0.0.13", has_tutor_plan=False)
        config_migrate.acknowledge_tutor_plan(cfg)
        self.assertFalse(config_migrate.migrate(cfg, "0.0.13", has_tutor_plan=False))


class DiagnosticsTest(unittest.TestCase):
    def test_bundle_masks_secrets_and_includes_logs(self):
        d = tempfile.mkdtemp(prefix="xy_diag_")
        try:
            log = os.path.join(d, "action.log")
            with open(log, "w", encoding="utf-8") as f:
                f.write("line\n")
            cfg = os.path.join(d, "config.json")
            with open(cfg, "w", encoding="utf-8") as f:
                json.dump({"api_key": "sk-secret", "nested": {"token": "t"}}, f)
            out, err = diagnostics.export_bundle(
                d, {"version": "1"}, log_paths=[log], config_path=cfg)
            self.assertIsNone(err)
            with zipfile.ZipFile(out) as z:
                names = z.namelist()
                self.assertIn("diagnostics.json", names)
                self.assertIn("logs/action.log", names)
                text = z.read("config.redacted.json").decode("utf-8")
                self.assertNotIn("sk-secret", text)
                self.assertNotIn('"t"', text)
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_same_second_exports_get_distinct_names(self):
        d = tempfile.mkdtemp(prefix="xy_diag2_")
        try:
            first = diagnostics._unique_zip_path(d, "20260101-000000")
            open(first, "w").close()
            second = diagnostics._unique_zip_path(d, "20260101-000000")
            self.assertNotEqual(first, second)
            self.assertTrue(second.endswith("-2.zip"))
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_failed_export_leaves_no_partial_zip(self):
        d = tempfile.mkdtemp(prefix="xy_diag3_")
        try:
            with mock.patch.object(diagnostics.zipfile, "ZipFile", side_effect=OSError("boom")):
                out, err = diagnostics.export_bundle(d, {})
            self.assertIsNone(out)
            self.assertTrue(err)
            leftovers = [n for n in os.listdir(d) if n.startswith("小羽诊断")]
            self.assertEqual(leftovers, [])
        finally:
            shutil.rmtree(d, ignore_errors=True)


class UpdateStageTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="xy_upd_")
        self.zip_path = os.path.join(self.dir, "pkg.zip")
        with zipfile.ZipFile(self.zip_path, "w") as z:
            z.writestr("app/readme.txt", "hello")
        with open(self.zip_path, "rb") as f:
            self.sha = hashlib.sha256(f.read()).hexdigest()

        outer = self

        class Handler(http.server.SimpleHTTPRequestHandler):
            def do_GET(self):
                with open(outer.zip_path, "rb") as f:
                    data = f.read()
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.httpd = socketserver.TCPServer(("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_stage_ok_and_wrong_sha_rejected(self):
        with mock.patch.object(update, "url_allowed", return_value=True):
            ok = update.stage_update("http://127.0.0.1:%d/pkg.zip" % self.port,
                                     self.sha, self.dir, "1.0.0")
            self.assertTrue(ok["ok"], ok.get("error"))
            self.assertTrue(os.path.isfile(os.path.join(ok["unpacked"], "app", "readme.txt")))
            bad = update.stage_update("http://127.0.0.1:%d/pkg.zip" % self.port,
                                      "0" * 64, self.dir, "1.0.1")
            self.assertFalse(bad["ok"])
            self.assertIn("SHA256", bad["error"])

    def test_update_download_url_must_be_https_whitelist(self):
        self.assertTrue(update.url_allowed(
            "https://github.com/fornow330/xiaoyu-pet/releases/download/v1/a.zip"))
        self.assertTrue(update.url_allowed(
            "https://my.feishu.cn/file/abc.zip"))
        self.assertFalse(update.url_allowed("http://github.com/a.zip"))
        self.assertFalse(update.url_allowed("https://evil.example/a.zip"))
        self.assertFalse(update.url_allowed("https://github.com.evil.example/a.zip"))

    def test_apply_script_waits_and_rolls_back(self):
        d = tempfile.mkdtemp(prefix="xy_apply_")
        try:
            p = update.write_apply_script(os.path.join(d, "app"),
                                          os.path.join(d, "staged"),
                                          "1.2.3", 4321, script_path=os.path.join(d, "a.cmd"))
            with open(p, encoding="utf-8") as f:
                text = f.read()
            self.assertIn("tasklist", text)
            self.assertIn("for /L", text)
            self.assertIn("4321", text)
            self.assertIn(":rollback", text)
            self.assertIn("move \"%BACKUP%\" \"%TARGET%\"", text)
        finally:
            shutil.rmtree(d, ignore_errors=True)


class StartupImportTest(unittest.TestCase):
    def test_sprites_import_does_not_pull_numpy(self):
        code = ("import sys; sys.path.insert(0, 'pet'); import sprites; "
                "print('numpy' in sys.modules)")
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
        out = subprocess.run([sys.executable, "-c", code], cwd=ROOT,
                             capture_output=True, text=True, timeout=30, env=env)
        self.assertEqual(out.returncode, 0, out.stderr[-300:])
        self.assertIn("False", out.stdout)


class AudioLevelTest(unittest.TestCase):
    def test_pcm_level_and_vad_threshold(self):
        data = struct.pack("<4h", -1000, 1000, -2000, 2000)
        self.assertAlmostEqual(audio_level.pcm_level(data), 1500.0)
        self.assertEqual(audio_level.pcm_level(b""), 0.0)
        self.assertEqual(audio_level.pcm_level(b"bad"), 0.0)
        self.assertEqual(audio_level.vad_threshold([]), 110.0)
        self.assertEqual(audio_level.vad_threshold([0, 100]), 150.0)  # 中位数 50 ×3
        self.assertEqual(audio_level.vad_threshold([200, 300, 400]), 260.0)  # 300 ×3 封顶
        self.assertEqual(audio_level.vad_threshold([20, 40, 60, 80]), 150.0)  # 中位数 50 ×3


class DesktopAiSafetyTest(unittest.TestCase):
    def test_existing_wenxin_is_never_force_killed(self):
        old = (dict(desktop_ai._READY), desktop_ai._LAST_ERROR[0])
        desktop_ai._READY["wenxin"] = False
        try:
            with mock.patch.object(desktop_ai, "_wenxin_page", return_value=None), \
                    mock.patch.object(desktop_ai, "_page_list", return_value=[]), \
                    mock.patch.object(desktop_ai, "_wenxin_pid", return_value=4321), \
                    mock.patch.object(desktop_ai.os.path, "exists", return_value=True), \
                    mock.patch.object(desktop_ai.subprocess, "Popen") as popen, \
                    mock.patch.object(desktop_ai.subprocess, "run") as run:
                self.assertFalse(desktop_ai.ensure_wenxin())
                popen.assert_not_called()
                run.assert_not_called()
            self.assertIn("不会强制", desktop_ai.last_error())
        finally:
            desktop_ai._READY["wenxin"] = old[0]["wenxin"]
            desktop_ai._LAST_ERROR[0] = old[1]


class ReminderControllerTest(unittest.TestCase):
    def test_schedule_fire_and_restore(self):
        cfg = {"reminders": [{"id": 7, "due": time.time() - 1, "text": "喝水"}]}
        fired = []
        saved = []
        timers = []

        class Owner:
            def _show_custom_reminder(self, text):
                fired.append(text)

        ctrl = pet_controllers.ReminderController(
            Owner(), cfg, lambda c: saved.append(True),
            lambda delay, cb: timers.append((delay, cb)))
        self.assertEqual(ctrl.restore(), 1)
        self.assertEqual(timers[0][0], 0)
        timers[0][1]()
        self.assertEqual(fired, ["喝水"])
        self.assertEqual(cfg["reminders"], [])
        self.assertTrue(saved)

    def test_voice_mute_state(self):
        st = pet_controllers.VoiceMuteState()
        self.assertFalse(st.muted())
        st.start(2, voice_on=True, now=100.0)
        self.assertTrue(st.muted(now=100.0))
        self.assertEqual(st.left(now=100.0), 120)
        self.assertFalse(st.muted(now=221.0))
        self.assertTrue(st.clear())

    def test_fire_keeps_reminder_when_ui_raises(self):
        cfg = {"reminders": [{"id": 8, "due": time.time() - 1, "text": "交图纸"}]}

        class Owner:
            def _show_custom_reminder(self, text):
                raise RuntimeError("弹窗失败")

        ctrl = pet_controllers.ReminderController(
            Owner(), cfg, lambda c: None, lambda delay, cb: None)
        self.assertFalse(ctrl.fire(8))
        self.assertEqual(len(cfg["reminders"]), 1,
                         "弹窗失败时不能先把提醒从列表里删掉")


    def test_long_reminder_is_chunked_not_overflowed(self):
        cfg = {"reminders": [{"id": 9, "due": time.time() + 30 * 86400, "text": "交图纸"}]}
        fired = []
        timers = []

        class Owner:
            def _show_custom_reminder(self, text):
                fired.append(text)

        ctrl = pet_controllers.ReminderController(
            Owner(), cfg, lambda c: None,
            lambda delay, cb: timers.append((delay, cb)))
        ctrl.restore()
        # 30 天不能直接塞给 QTimer（32 位毫秒会溢出），必须先切成 12 小时一段
        self.assertEqual(timers[0][0], pet_controllers.ReminderController.MAX_DELAY_MS)
        timers[0][1]()                      # 模拟 12 小时后到点
        self.assertEqual(fired, [])          # 真实时间没到，不能误报
        self.assertEqual(len(cfg["reminders"]), 1)
        self.assertGreaterEqual(timers[-1][0], 0)

    def test_fire_retries_after_ui_error(self):
        """弹窗失败后不能把提醒永久悬空，应在一分钟后重试。"""
        cfg = {"reminders": [{"id": 8, "due": time.time() - 1, "text": "交图纸"}]}
        timers = []

        class Owner:
            def _show_custom_reminder(self, text):
                raise RuntimeError("弹窗失败")

        ctrl = pet_controllers.ReminderController(
            Owner(), cfg, lambda c: None,
            lambda delay, cb: timers.append((delay, cb)))
        self.assertFalse(ctrl.fire(8))
        self.assertEqual(len(cfg["reminders"]), 1)
        self.assertEqual(len(timers), 1)
        self.assertGreaterEqual(timers[0][0], 59000)
        self.assertLessEqual(timers[0][0], 61000)


class ReminderToolHelpersTest(unittest.TestCase):
    def test_reminder_id_is_monotonic_after_cancel(self):
        cfg = {"reminder_seq": 3, "reminders": []}
        self.assertEqual(pet_ai_tools_mixin._next_reminder_id(cfg, []), 4)
        self.assertEqual(pet_ai_tools_mixin._next_reminder_id(cfg, []), 5)
        # 旧提醒被取消后，编号仍不能回收，避免旧 singleShot 命中新提醒。
        self.assertEqual(cfg["reminder_seq"], 5)

    def test_corrupt_due_does_not_crash_sort(self):
        recs = [{"id": 1, "due": "坏值", "text": "A"},
                {"id": 2, "due": 100.0, "text": "B"}]
        self.assertEqual(sorted(recs, key=pet_ai_tools_mixin._reminder_due)[0]["id"], 1)

    def test_generic_seq_id_is_monotonic_for_notes(self):
        cfg = {"note_seq": 4, "notes": [{"id": 2}, {"id": "坏"}]}
        self.assertEqual(pet_controllers.next_seq_id(cfg, "note_seq", cfg["notes"]), 5)
        self.assertEqual(pet_controllers.next_seq_id(cfg, "note_seq", []), 6)

    def test_quick_reminder_no_longer_reuses_cancelled_id(self):
        # 直接校验编号分配逻辑本身：取消最大编号后新增必须继续递增。
        cfg = {"reminder_seq": 9, "reminders": []}
        self.assertEqual(pet_focus_mixin.next_seq_id(cfg, "reminder_seq", []), 10)
        self.assertEqual(pet_focus_mixin.next_seq_id(cfg, "reminder_seq", []), 11)


class ReminderDefensiveTest(unittest.TestCase):
    def _ctrl(self, cfg):
        fired = []
        timers = []

        class Owner:
            def _show_custom_reminder(self, text):
                fired.append(text)

        ctrl = pet_controllers.ReminderController(
            Owner(), cfg, lambda c: None,
            lambda delay, cb: timers.append((delay, cb)))
        return ctrl, fired, timers

    def test_bad_due_is_still_scheduled_instead_of_dropped(self):
        cfg = {"reminders": [{"id": 1, "due": "坏值", "text": "喝水"}]}
        ctrl, fired, timers = self._ctrl(cfg)
        self.assertEqual(ctrl.restore(), 1)
        self.assertEqual(len(timers), 1)
        timers[0][1]()
        self.assertEqual(fired, ["喝水"])
        self.assertEqual(cfg["reminders"], [])

    def test_non_numeric_id_no_longer_blocks_lookup(self):
        cfg = {"reminders": [{"id": "坏", "due": time.time() - 1, "text": "坏记录"},
                             {"id": "7", "due": time.time() - 1, "text": "交图纸"}]}
        ctrl, fired, _timers = self._ctrl(cfg)
        self.assertTrue(ctrl.fire("7"))
        self.assertEqual(fired, ["交图纸"])
        self.assertEqual([r["id"] for r in cfg["reminders"]], ["坏"])


class ConfigDefaultIsolationTest(unittest.TestCase):
    def test_load_cfg_deep_copies_nested_defaults(self):
        old_memory = dict(pet_config_store.DEFAULT_CFG["memory"])
        old_stats = dict(pet_config_store.DEFAULT_CFG["focus_stats"])
        cfg = pet_config_store.load_cfg()
        self.assertIsNot(cfg["memory"], pet_config_store.DEFAULT_CFG["memory"])
        self.assertIsNot(cfg["focus_stats"], pet_config_store.DEFAULT_CFG["focus_stats"])
        cfg["memory"]["name"] = "__test__"
        cfg["focus_stats"]["minutes"] = 999
        self.assertNotEqual(pet_config_store.DEFAULT_CFG["memory"].get("name"), "__test__")
        self.assertNotEqual(pet_config_store.DEFAULT_CFG["focus_stats"].get("minutes"), 999)
        self.assertEqual(pet_config_store.DEFAULT_CFG["memory"], old_memory)
        self.assertEqual(pet_config_store.DEFAULT_CFG["focus_stats"], old_stats)


class ToolFailureTextTest(unittest.TestCase):
    def test_focus_tool_survives_corrupt_config_fallback(self):
        had_cfg = hasattr(pet_ai_tools_mixin, "CFG")
        cfg_old = getattr(pet_ai_tools_mixin, "CFG", None)
        started = []

        class Pet:
            focus_on = False
            def _focus_default_minutes(self):
                return 25
            def start_focus_minutes(self, mins):
                started.append(mins)

        try:
            pet_ai_tools_mixin.CFG = {"focus_min": "坏值"}
            msg = pet_ai_tools_mixin.PetAiToolsMixin._tool_focus_timer(
                Pet(), {"action": "start", "minutes": "坏值"})
            self.assertIn("25", msg)
            self.assertEqual(started, [25])
        finally:
            if had_cfg:
                pet_ai_tools_mixin.CFG = cfg_old
            else:
                del pet_ai_tools_mixin.CFG

    def test_web_search_reports_browser_failure(self):
        class Pet:
            pass

        with mock.patch.object(pet_ai_tools_mixin.webbrowser, "open", return_value=False):
            msg = pet_ai_tools_mixin.PetAiToolsMixin._tool_web_search(Pet(), {"query": "小羽"})
        self.assertIn("没打开", msg)

    def test_open_app_reports_popen_failure(self):
        class Pet:
            pass

        with mock.patch.object(pet_ai_tools_mixin.subprocess, "Popen",
                               side_effect=OSError("拒绝访问")):
            msg = pet_ai_tools_mixin.PetAiToolsMixin._tool_open_app(Pet(), {"name": "记事本"})
        self.assertIn("打不开", msg)
        self.assertIn("拒绝访问", msg)


class PresenceCaptureTest(unittest.TestCase):
    def test_capture_size_keeps_small_and_scales_large(self):
        self.assertEqual(presence._capture_size(3840, 2160), (1280, 720))
        self.assertEqual(presence._capture_size(1000, 4000), (320, 1280))
        self.assertEqual(presence._capture_size(800, 600), (800, 600))
        self.assertEqual(presence._capture_size(0, 10), (1, 1))


class RepeatGuardTest(unittest.TestCase):
    def test_life_uses_idle_before_repeating_exhausted_work_rest(self):
        now = datetime.datetime(2026, 11, 24, 16, 42)
        seen = {s["key"] for s in life.LIFE_MOMENTS if s["group"] in ("work", "rest")}
        groups = {"work", "rest"}
        chosen = set()
        for _ in range(20):
            s = life.choose(now=now, city="武汉", online=True, battery=90,
                            seen=seen, groups_seen=groups)
            self.assertNotIn(s["key"], seen)
            self.assertEqual(s["group"], "idle")
            chosen.add(s["key"])
            seen.add(s["key"])
        self.assertEqual(len(chosen), 20)   # 20 条闲时句必须先全部用完

    def test_life_least_recent_when_everything_used(self):
        now = datetime.datetime(2026, 11, 24, 16, 42)
        seen = {s["key"] for s in life.LIFE_MOMENTS}
        last = {s["key"]: float(i) for i, s in enumerate(life.LIFE_MOMENTS)}
        cands = [s for s in life.LIFE_MOMENTS
                 if s["group"] not in life.ONCE_A_DAY_GROUPS and s["group"] != "system"]
        oldest = {s["key"] for s in sorted(cands, key=lambda x: last[x["key"]])[:5]}
        for _ in range(10):
            s = life.choose(now=now, city="武汉", online=True, battery=90,
                            seen=seen, groups_seen=set(), last=last)
            self.assertIn(s["key"], oldest)

    def test_presence_topic_lines_do_not_repeat_back_to_back(self):
        used = []
        for _ in range(6):
            line = presence.topic_reply("工程图纸 施工", "", avoid=used)
            self.assertTrue(line)
            self.assertNotIn(line, used)
            used.append(line)
        self.assertEqual(len(used), 6)


class SpritesProfileCacheTest(unittest.TestCase):
    def test_profiles_are_shared_between_steps(self):
        a = sprites._profiles(64, 96, {"y": 0, "h": 96})
        b = sprites._profiles(64, 96, {"y": 0, "h": 96})
        self.assertIs(a, b)
        self.assertEqual(a[0].shape, (1, 64))
        self.assertEqual(a[1].shape, (96, 1))

    def test_byte_budget_evicts_before_count_limit(self):
        class _Pm:
            def __init__(self, w, h):
                self._w, self._h = w, h

            def width(self):
                return self._w

            def height(self):
                return self._h

        d = {}
        # 4K 一张约 31.6MB；给 40MB 预算，只应留下最新一张，而不是按 48 张堆满。
        for i in range(4):
            sprites._lru_put_budget(d, i, _Pm(3840, 2160), 48, 40 * 1024 * 1024)
        self.assertEqual(len(d), 1)
        self.assertIn(3, d)
        self.assertGreater(sprites.cache_bytes(d), 30 * 1024 * 1024)


class OcrBridgeShutdownTest(unittest.TestCase):
    def test_shutdown_does_not_wait_for_active_request(self):
        class _Proc:
            def __init__(self):
                self.stdin = None
                self.terminated = False
                self.killed = False

            def terminate(self):
                self.terminated = True

            def wait(self, timeout=None):
                return 0

            def kill(self):
                self.killed = True

        proc = _Proc()
        old = ocr_bridge._WORKER[0]
        ocr_bridge._WORKER[0] = proc
        ocr_bridge._WORKER_LOCK.acquire()
        try:
            started = time.time()
            ok = ocr_bridge.shutdown(timeout=0.05)
            elapsed = time.time() - started
        finally:
            ocr_bridge._WORKER_LOCK.release()
            ocr_bridge._WORKER[0] = old
        self.assertFalse(ok)
        self.assertTrue(proc.terminated)
        self.assertLess(elapsed, 1.0)


class LocalLlmStartupTest(unittest.TestCase):
    def test_safe_target_rejects_escape_and_absolute(self):
        d = tempfile.mkdtemp(prefix="xy_zip3_")
        try:
            local_llm._safe_target(d, os.path.join("bin", "llama-server.exe"))
            for bad in ("../evil.exe", "..\\evil.exe", "C:\\Windows\\evil.exe"):
                with self.assertRaises(IOError):
                    local_llm._safe_target(d, bad)
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_zip_ok_deep_catches_crc_corruption(self):
        d = tempfile.mkdtemp(prefix="xy_zip4_")
        try:
            p = os.path.join(d, "crc.zip")
            payload = b"x" * 64
            with zipfile.ZipFile(p, "w", zipfile.ZIP_STORED) as z:
                z.writestr("llama-server.exe", payload)
            self.assertTrue(local_llm._zip_ok(p))
            self.assertTrue(local_llm._zip_ok(p, deep=True))
            with open(p, "rb") as f:
                data = bytearray(f.read())
            idx = data.find(payload)
            self.assertGreater(idx, 0)
            data[idx] = ord("y")
            with open(p, "wb") as f:
                f.write(data)
            self.assertTrue(local_llm._zip_ok(p))           # 浅检只看结构
            self.assertFalse(local_llm._zip_ok(p, deep=True))
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_zip_ok_rejects_truncated_package(self):
        d = tempfile.mkdtemp(prefix="xy_zip_")
        try:
            good = os.path.join(d, "good.zip")
            with zipfile.ZipFile(good, "w") as z:
                z.writestr("llama-server.exe", "x" * 100)
            self.assertTrue(local_llm._zip_ok(good))
            bad = os.path.join(d, "bad.zip")
            with open(bad, "wb") as f:
                f.write(b"PK\x03\x04" + b"junk" * 1000)
            self.assertFalse(local_llm._zip_ok(bad))
            self.assertFalse(local_llm._zip_ok(os.path.join(d, "missing.zip")))
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_ensure_runtime_drops_corrupt_zip(self):
        d = tempfile.mkdtemp(prefix="xy_zip2_")
        old = (local_llm.ZIP_PATH, local_llm.RUNTIME_DIR, local_llm.LLM_DIR,
               local_llm.RUNTIME_URLS, local_llm._find_exe, local_llm._download)
        try:
            zip_path = os.path.join(d, "runtime.zip")
            with open(zip_path, "wb") as f:
                f.write(b"junk")
            local_llm.ZIP_PATH = zip_path
            local_llm.RUNTIME_DIR = os.path.join(d, "runtime")
            local_llm.LLM_DIR = d
            local_llm.RUNTIME_URLS = ("https://example.invalid/runtime.zip",)
            local_llm._find_exe = lambda: None

            def _fail(*a, **k):
                raise IOError("offline")

            local_llm._download = _fail
            with self.assertRaises(RuntimeError):
                local_llm._ensure_runtime(None)
            self.assertFalse(os.path.exists(zip_path))
        finally:
            (local_llm.ZIP_PATH, local_llm.RUNTIME_DIR, local_llm.LLM_DIR,
             local_llm.RUNTIME_URLS, local_llm._find_exe, local_llm._download) = old
            shutil.rmtree(d, ignore_errors=True)

    def test_failed_start_releases_process_and_log(self):
        class _Proc:
            def poll(self):
                return 1

            def terminate(self):
                pass

            def kill(self):
                pass

            def wait(self, timeout=None):
                return 0

        tmp = tempfile.mkdtemp(prefix="xy_llm_")
        old_dir, old_log = local_llm.LLM_DIR, local_llm.LOG_PATH
        old_orphan = local_llm._kill_orphan_servers
        local_llm.LLM_DIR = tmp
        local_llm.LOG_PATH = os.path.join(tmp, "server.log")
        local_llm._kill_orphan_servers = lambda: None
        try:
            with mock.patch.object(local_llm.subprocess, "Popen",
                                   return_value=_Proc()):
                with self.assertRaises(RuntimeError):
                    local_llm._start_server("fake-llama.exe", None)
            self.assertIsNone(local_llm._proc)
            self.assertIsNone(local_llm._log)
            self.assertFalse(local_llm._ready)
        finally:
            local_llm.LLM_DIR, local_llm.LOG_PATH = old_dir, old_log
            local_llm._kill_orphan_servers = old_orphan
            shutil.rmtree(tmp, ignore_errors=True)


class UpdateSignatureTest(unittest.TestCase):
    @staticmethod
    def _key():
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        key = Ed25519PrivateKey.generate()
        pub = base64.b64encode(key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode("ascii")
        return key, pub

    def test_signed_manifest_verifies_and_tamper_is_rejected(self):
        key, pub = self._key()
        data = {"versionName": "1.2.3", "downloadUrl": "https://example.com/a.zip",
                "sha256": "a" * 64, "size": 1024}
        data["sigEd25519"] = base64.b64encode(
            key.sign(update.manifest_payload(data))).decode("ascii")
        self.assertEqual(update.verify_manifest(data, pub)[0], "ok")
        data["sha256"] = "b" * 64
        self.assertEqual(update.verify_manifest(data, pub)[0], "invalid")

    def test_unsigned_manifest_is_flagged_not_rejected(self):
        status, note = update.verify_manifest({"versionName": "1.2.3"})
        self.assertEqual(status, "unsigned")
        self.assertIn("没有签名", note)


class OcrBridgeTest(unittest.TestCase):
    def test_ask_worker_returns_busy_instead_of_blocking(self):
        import ocr_bridge
        ocr_bridge._WORKER_LOCK.acquire()
        try:
            got = ocr_bridge._ask_worker("nope.png", wait=0.05)
            self.assertIs(got, ocr_bridge._BUSY)
        finally:
            ocr_bridge._WORKER_LOCK.release()

    def test_run_once_releases_its_slot_on_failure(self):
        import ocr_bridge
        with mock.patch.object(ocr_bridge.subprocess, "run", side_effect=OSError("boom")):
            self.assertEqual(ocr_bridge._run_once("nope.png", timeout=1), [])
        got = [ocr_bridge._RUN_ONCE_SLOTS.acquire(timeout=0.1) for _ in range(2)]
        self.assertEqual(got, [True, True])
        for _ in range(2):
            ocr_bridge._RUN_ONCE_SLOTS.release()


class MacroStoreTest(unittest.TestCase):
    def test_scale_point_follows_screen_size(self):
        self.assertEqual(macros.scale_point(960, 540, (1920, 1080), (2560, 1440)),
                         (1280, 720))
        self.assertEqual(macros.scale_point(960, 540, (1920, 1080), (1920, 1080)),
                         (960, 540))
        # 副屏负坐标保持原值，不做比例换算
        self.assertEqual(macros.scale_point(-500, 300, (1920, 1080), (2560, 1440)),
                         (-500, 300))

    def test_load_returns_recorded_screen(self):
        d = tempfile.mkdtemp(prefix="xy_macro2_")
        try:
            store = macros.MacroStore(d)
            store.save("run", [{"t": 0, "type": "mouse_move", "x": 10, "y": 10}],
                       (1920, 1080))
            name, events, screen = store.load("run")
            self.assertEqual(name, "run")
            self.assertEqual(len(events), 1)
            self.assertEqual(screen, [1920, 1080])
            self.assertFalse([f for f in os.listdir(d) if f.endswith(".tmp")])
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_map_point_handles_virtual_desktop_and_negative_coords(self):
        rec = [-1920, 0, 3840, 1080]
        cur = [-1920, 0, 3840, 1080]
        self.assertEqual(macros.map_point(-960, 540, rec, cur), (-960, 540))
        # 分辨率变化时按虚拟桌面整体比例映射，副屏负坐标也参与计算
        self.assertEqual(macros.map_point(-960, 540, rec, [0, 0, 3840, 2160]),
                         (960, 1080))

    def test_store_keeps_virtual_desktop_meta(self):
        d = tempfile.mkdtemp(prefix="xy_macro3_")
        try:
            store = macros.MacroStore(d)
            store.save("run", [{"t": 0, "type": "mouse_move", "x": -5, "y": 10}],
                       (1920, 1080), desktop=[-1920, 0, 3840, 1080])
            name, events, screen, desktop = store.load_meta("run")
            self.assertEqual(name, "run")
            self.assertEqual(screen, [1920, 1080])
            self.assertEqual(desktop, [-1920, 0, 3840, 1080])
            self.assertEqual(store.load("run")[0:3], ("run", events, [1920, 1080]))
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_store_rename_copy_delete_import_export(self):
        d = tempfile.mkdtemp(prefix="xy_macro4_")
        out = tempfile.mkdtemp(prefix="xy_macro_out_")
        try:
            store = macros.MacroStore(d)
            store.save("a", [{"t": 0, "type": "key_down", "vk": 65}], (1, 1))
            self.assertEqual(store.rename("a", "b"), "b")
            self.assertTrue(store.exists("b"))
            self.assertFalse(store.exists("a"))
            self.assertEqual(store.copy("b", "c"), "c")
            self.assertTrue(store.exists("c"))
            dest = os.path.join(out, "export.json")
            store.export_to("b", dest)
            self.assertTrue(os.path.exists(dest))
            self.assertTrue(store.delete("b"))
            imported = store.import_from(dest)
            self.assertTrue(store.exists(imported))
            self.assertTrue(store.delete("b"))
            self.assertFalse(store.exists("b"))
        finally:
            shutil.rmtree(d, ignore_errors=True)
            shutil.rmtree(out, ignore_errors=True)

    def test_player_releases_held_keys_and_buttons(self):
        """回放中途停止时，不能把还按着的键鼠留在系统里。"""
        class _User32:
            def __init__(self):
                self.calls = []

            def keybd_event(self, vk, scan, flags, extra):
                self.calls.append(("key", vk, flags))

            def mouse_event(self, flag, dx, dy, data, extra):
                self.calls.append(("mouse", flag, data))

        player = macros.MacroPlayer([])
        player._held_keys.add(65)
        player._held_buttons.add("left")
        u = _User32()
        player._release_held(u)
        self.assertEqual(player._held_keys, set())
        self.assertEqual(player._held_buttons, set())
        self.assertIn(("key", 65, macros.KEYEVENTF_KEYUP), u.calls)
        self.assertIn(("mouse", macros.MOUSEEVENTF_LEFTUP, 0), u.calls)

    def test_player_f12_requests_stop(self):
        class _User32:
            def GetAsyncKeyState(self, vk):
                return 0x8000 if vk == macros.VK_F12 else 0

        player = macros.MacroPlayer([])
        player._user32 = _User32()
        self.assertTrue(player._hotkey_stop())
        self.assertTrue(player._stopped_by_hotkey)
        self.assertEqual(player._stop_message(), "已按 F12 停止")

    def test_names_survive_file_removed_mid_scan(self):
        d = tempfile.mkdtemp(prefix="xy_macro_")
        try:
            store = macros.MacroStore(d)
            store.save("a", [])
            store.save("b", [])
            real = os.path.getmtime

            def flaky(path):
                if str(path).endswith("a.json"):
                    raise FileNotFoundError(path)
                return real(path)

            with mock.patch.object(macros.os.path, "getmtime", flaky):
                names = store.names()
            self.assertEqual(names, ["b", "a"])
        finally:
            shutil.rmtree(d, ignore_errors=True)


class SoftLogTest(unittest.TestCase):
    def test_same_site_is_deduped_and_stays_valid_json(self):
        old = os.environ.get("APPDATA")
        d = tempfile.mkdtemp(prefix="xy_softlog_")
        os.environ["APPDATA"] = d
        try:
            softlog._LAST.clear()
            softlog.log_exception("unit.test", ValueError("bad"), gap=30)
            softlog.log_exception("unit.test", ValueError("bad again"), gap=30)
            with open(os.path.join(d, "XiaoyuPet", "debug.log"),
                      encoding="utf-8") as f:
                lines = [ln for ln in f.read().splitlines() if ln.strip()]
            self.assertEqual(len(lines), 1)
            rec = json.loads(lines[0])
            self.assertEqual(rec["status"], "soft")
            self.assertIn("unit.test", rec["action"])
        finally:
            if old is None:
                os.environ.pop("APPDATA", None)
            else:
                os.environ["APPDATA"] = old
            shutil.rmtree(d, ignore_errors=True)


class StartupProfileTest(unittest.TestCase):
    def test_rotation_shifts_every_generation(self):
        d = tempfile.mkdtemp(prefix="xy_startup_")
        try:
            p = os.path.join(d, "startup.log")
            with open(p, "w", encoding="utf-8") as f:
                f.write("current" + "x" * 70000)
            with open(p + ".1", "w", encoding="utf-8") as f:
                f.write("g1")
            with open(p + ".2", "w", encoding="utf-8") as f:
                f.write("g2")
            startup_profile.StartupProfiler(p, "0.0.1", max_bytes=64 * 1024)

            def read_tail(suffix):
                with open(p + suffix, encoding="utf-8") as f:
                    return f.read()

            self.assertTrue(read_tail(".1").startswith("current"))
            self.assertEqual(read_tail(".2"), "g1")
            self.assertEqual(read_tail(".3"), "g2")
        finally:
            shutil.rmtree(d, ignore_errors=True)


class HotkeyParseTest(unittest.TestCase):
    def test_parse_combinations(self):
        self.assertEqual(hotkeys.parse_hotkey("Ctrl+Shift+A"), (0x0002 | 0x0004, ord("A")))
        self.assertEqual(hotkeys.parse_hotkey(" ctrl + alt + f5 "), (0x0003, 0x74))
        self.assertEqual(hotkeys.parse_hotkey("win+q"), (0x0008, ord("Q")))

    def test_parse_invalid(self):
        for bad in ("", "Ctrl+", "F25", "Ctrl+Shift"):
            self.assertIsNone(hotkeys.parse_hotkey(bad))


class UpdateBackupPruneTest(unittest.TestCase):
    def test_keeps_newest_three_and_leaves_others(self):
        d = tempfile.mkdtemp(prefix="xy_old_")
        try:
            app = os.path.join(d, "小羽桌宠")
            os.makedirs(app)
            for i in range(1, 6):
                p = os.path.join(d, "小羽桌宠.old.0.0.%d" % i)
                os.makedirs(p)
                os.utime(p, (1000 + i, 1000 + i))
            other = os.path.join(d, "小羽桌宠.old.bak.d")
            os.makedirs(other)
            os.utime(other, (1001, 1001))
            removed = update.prune_backups(app, keep=3)
            self.assertEqual(removed, 2)
            left = sorted(n for n in os.listdir(d) if n.startswith("小羽桌宠.old.0.0."))
            self.assertEqual(left, ["小羽桌宠.old.0.0.3",
                                    "小羽桌宠.old.0.0.4",
                                    "小羽桌宠.old.0.0.5"])
            self.assertTrue(os.path.isdir(other))
        finally:
            shutil.rmtree(d, ignore_errors=True)


class UpdateSignedPreferenceTest(unittest.TestCase):
    def test_signed_source_wins_over_higher_unsigned(self):
        def fake_fetch(url):
            if url == "signed":
                return {"latest": "1.0.5", "url": "https://github.com/a.zip",
                        "notes": "", "source": "signed", "sha256": "0" * 64,
                        "size": 10, "minVersion": "", "signed": True}
            return {"latest": "9.9.9", "url": "https://github.com/b.zip",
                    "notes": "", "source": "evil", "sha256": "1" * 64,
                    "size": 10, "minVersion": "", "signed": False}

        with mock.patch.object(update, "MANIFEST_URLS", ("signed", "unsigned")), \
                mock.patch.object(update, "_fetch_one", side_effect=fake_fetch):
            res = update.check_update("1.0.4")
        self.assertEqual(res["latest"], "1.0.5")
        self.assertEqual(res["source"], "signed")
        self.assertTrue(res["signed"])
        self.assertTrue(res["newer"])


class ClipStoreTest(unittest.TestCase):
    def test_atomic_save_and_reload(self):
        d = tempfile.mkdtemp(prefix="xy_clip_")
        try:
            p = os.path.join(d, "clipboard.json")
            store = extras.ClipStore(p, 5)
            self.assertTrue(store.push("第一条"))
            self.assertFalse(os.path.exists(p + ".tmp"))
            store2 = extras.ClipStore(p, 5)
            self.assertEqual(store2.items[0]["text"], "第一条")

            with open(p, "w", encoding="utf-8") as f:
                f.write("{坏掉的 json")
            self.assertEqual(extras.ClipStore(p, 5).items, [])
        finally:
            shutil.rmtree(d, ignore_errors=True)


class VoiceQueueTest(unittest.TestCase):
    def _speaker(self):
        cls = voice.build({})
        sp = cls({})
        plays = []
        sp.play_wav.connect(plays.append)
        return sp, plays

    def test_queue_plays_one_at_a_time(self):
        sp, plays = self._speaker()
        sp._enqueue("a.mp3")
        sp._enqueue("b.mp3")
        self.assertEqual(plays, ["a.mp3"])
        with sp._lock:
            sp._playing = False
        sp._pump()
        self.assertEqual(plays, ["a.mp3", "b.mp3"])
        self.assertEqual(len(sp._queue), 0)

    def test_queue_is_bounded_and_drops_oldest(self):
        sp, plays = self._speaker()
        sp._playing = True                 # 假装有一句正在播，后面的都排在队列里
        for i in range(12):
            sp._enqueue("p%d.mp3" % i)
        self.assertEqual(len(sp._queue), voice._PLAY_QUEUE_MAX)
        self.assertEqual(sp._queue, ["p%d.mp3" % i for i in range(4, 12)])
        self.assertEqual(plays, [])

    def test_consecutive_same_path_is_not_queued_twice(self):
        sp, plays = self._speaker()
        sp._playing = True
        sp._enqueue("same.mp3")
        sp._enqueue("same.mp3")
        self.assertEqual(sp._queue, ["same.mp3"])
        self.assertEqual(plays, [])

    def test_no_player_clears_backlog(self):
        sp, _plays = self._speaker()
        sp._player_tried = True
        sp.player = None
        sp._enqueue("a.mp3")
        sp._enqueue("b.mp3")
        sp._play_file("a.mp3")
        self.assertEqual(len(sp._queue), 0)
        self.assertFalse(sp._playing)


if __name__ == "__main__":
    unittest.main()

