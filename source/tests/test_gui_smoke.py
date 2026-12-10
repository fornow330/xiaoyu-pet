# -*- coding: utf-8 -*-
"""Qt offscreen 冒烟：把主文件、聊天窗、私教窗、体检窗各创建一次。

不弹真窗口、不联网、不写用户配置；只抓“拆分后初始化就报错”的问题。
运行：
    python -m unittest tests.test_gui_smoke -v
"""
import atexit
import os
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pet"))
_TMP = tempfile.mkdtemp(prefix="xy_gui_smoke_")
os.environ["APPDATA"] = _TMP
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
atexit.register(shutil.rmtree, _TMP, True)

from PyQt5.QtCore import QPoint, QRect, Qt, QTime  # noqa: E402
from PyQt5.QtGui import QPainter, QPixmap  # noqa: E402
from PyQt5.QtWidgets import QApplication, QWidget  # noqa: E402
import main  # noqa: E402
import pet_config_store  # noqa: E402
import pet_diary_store  # noqa: E402
import pet_lifecycle_mixin  # noqa: E402
import macros  # noqa: E402
import macro_ui  # noqa: E402
import ui_kit  # noqa: E402


class _Bubble:
    def show_text(self, *args, **kwargs):
        return None


class _Speaker:
    def say(self, *args, **kwargs):
        return None


class _Sprites:
    char_h = 300
    canvas_h = 324


class _FakePet(QWidget):
    def __init__(self):
        super().__init__()
        self.resize(260, 340)
        self.sprites = _Sprites()
        self.scale_h = 300
        self.bubble = _Bubble()
        self.speaker = _Speaker()
        self.domain_on = False
        self.voice_on = False
        self.ptt_ear = None

    def affinity_text(self):
        return "Lv.1"

    def hotkey_map(self):
        return {}

    def reset_position(self):
        return None

    def open_memory(self):
        return None

    def apply_scale(self, *_args, **_kwargs):
        return None

    def apply_settings(self, *_args, **_kwargs):
        return None

    def tail_point(self):
        return QPoint(0, 0)

    def recent_errors(self, _limit=12):
        return []

    def selfcheck_rows(self):
        return []

    def voice_mute_left(self):
        return 0

    def suspend_hotkey(self):
        return None

    def start_hotkey(self):
        return None

    def tutor_remind(self, force=False):
        return None


class GuiSmokeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.pet = _FakePet()

    def _make(self, factory):
        win = factory(self.pet)
        win.resize(360, 500)
        win.show()
        self.app.processEvents()
        self.assertTrue(win.isVisible())
        win.close()
        self.app.processEvents()
        win.deleteLater()
        self.app.processEvents()
        return win

    def test_menu_and_tray_live_in_menu_ui(self):
        self.assertEqual(main.PetWindow.build_menu.__module__, "menu_ui")
        self.assertEqual(main.PetWindow.build_tray.__module__, "menu_ui")
        self.assertEqual(main.PetWindow.start_hotkey.__module__, "hotkey_ui")

    def test_chat_window_builds(self):
        self.assertEqual(main.ChatWindow.__module__, "chat_ui")
        self._make(main.ChatWindow)

    def test_aux_tick_throttles_keyboard_sensing(self):
        class _Aux:
            _next_eye = 0.0
            _next_edge = 0.0
            _next_clip = 0.0
            _next_dnd = 0.0
            _eye_gap = 0.2
            _next_sense = 0.0
            sense = 0

            def isVisible(self):
                return True

            def on_sense_tick(self):
                type(self).sense += 1

            def update_look(self):
                return None

            def edge_tick(self):
                return None

            def on_clip_tick(self):
                return None

            def on_dnd_tick(self):
                return None

        pet = _Aux()
        for t in (0.0, 0.04, 0.09, 0.13, 0.18):
            main.PetWindow._aux_tick(pet, t)
        # 0 / 0.09 / 0.18 各一次，40ms、130ms 处的采样被节流掉
        self.assertEqual(pet.sense, 3)

    def test_life_tick_postpones_while_media_playing(self):
        now = time.time()

        class _Bubble:
            def isVisible(self):
                return False

        class _Pet:
            _life_net_at = now
            _life_next = 0.0
            _life_scene = None
            sleeping = deep_sleep = domain_on = busy_move = dragging = False
            focus_on = False
            edge_mode = None
            bubble = _Bubble()

            def isVisible(self):
                return True

            def _video_is_playing(self):
                return True

        pet = _Pet()
        main.PetWindow.on_life_tick(pet)
        self.assertGreaterEqual(pet._life_next, now + 59)
        self.assertIsNone(pet._life_scene)

    def test_life_tick_skips_when_auto_dnd_active(self):
        """全屏会议/游戏中自动免打扰时，生活片段也不要冒出来盖住画面。"""
        now = time.time()

        class _Bubble:
            def isVisible(self):
                return False

        class _Pet:
            _life_net_at = now
            _life_next = 0.0
            _life_scene = None
            _dnd_reason = "全屏应用"
            sleeping = deep_sleep = domain_on = busy_move = dragging = False
            focus_on = False
            edge_mode = None
            bubble = _Bubble()

            def isVisible(self):
                return True

            def _video_is_playing(self):
                return False

        pet = _Pet()
        main.PetWindow.on_life_tick(pet)
        self.assertIsNone(pet._life_scene)
        self.assertEqual(pet._life_next, 0.0)

    def test_life_tick_does_not_check_network_while_sleeping(self):
        """睡着/专注时不需要生活文案，也不该每 5 分钟起一次网络/电量线程。"""
        now = time.time()

        class _Bubble:
            def isVisible(self):
                return False

        class _Pet:
            _life_net_at = now - 301
            _life_next = 0.0
            _life_scene = None
            _dnd_reason = ""
            sleeping = True
            deep_sleep = True
            domain_on = busy_move = dragging = False
            focus_on = False
            edge_mode = None
            bubble = _Bubble()

            def isVisible(self):
                return True

        with mock.patch.object(main.threading, "Thread") as thread:
            main.PetWindow.on_life_tick(_Pet())
            thread.assert_not_called()

    def test_care_tick_respects_auto_dnd(self):
        """全屏/会议自动免打扰时，主动关心也不该出来说话。"""
        class _Pet:
            _dnd_reason = "全屏应用"
            domain_on = False
            focus_on = False
            sleeping = False
            said = 0

            def _check_battery_alert(self):
                pass

            def isVisible(self):
                return True

            def _care_say(self, *_a, **_k):
                self.said += 1

        pet = _Pet()
        main.PetWindow.on_care_tick(pet)
        self.assertEqual(pet.said, 0)

    def test_quiet_switch_off_disables_window(self):
        with mock.patch.dict(main.CFG, {"quiet_on": False,
                                        "quiet_start": "00:00",
                                        "quiet_end": "23:59"}):
            self.assertFalse(main.SpeechBubble._quiet_now())

    def test_battery_check_is_throttled(self):
        """低电量阈值变化慢，30 秒一次的定时器不该每次都碰 psutil。"""
        class _Pet:
            sleeping = False

        pet = _Pet()
        with mock.patch("psutil.sensors_battery", return_value=None) as battery:
            main.PetWindow._check_battery_alert(pet)
            main.PetWindow._check_battery_alert(pet)
            self.assertEqual(battery.call_count, 1)

    def test_focus_is_single_dnd_source(self):
        """专注不再在 on_reminder 里单独判断，统一由自动免打扰返回原因。"""
        class _Pet:
            focus_on = True

            def _dnd_full_reset(self):
                pass

        self.assertEqual(main.PetWindow._auto_dnd_reason(_Pet()), "专注计时")

    def test_presence_context_respects_auto_dnd(self):
        """全屏/会议免打扰时，前台 OCR 感知也不该切进去搭话。"""
        class _Bubble:
            checked = 0

            def isVisible(self):
                self.checked += 1
                return False

        class _Pet:
            _dnd_reason = "会议中"
            sleeping = False
            domain_on = False
            focus_on = False
            bubble = _Bubble()

            def isVisible(self):
                return True

        pet = _Pet()
        main.PetWindow._on_presence_context(pet, {"title": "会议", "text": ""})
        self.assertEqual(pet.bubble.checked, 0)

    def test_crash_log_historical_detection(self):
        """旧崩溃日志要能和本次启动后的新崩溃区分开，诊断页不吓人。"""
        tmp = tempfile.mkdtemp(dir=_TMP)
        try:
            path = os.path.join(tmp, "crash.log")
            with open(path, "w", encoding="utf-8") as f:
                f.write("old crash\n")
            os.utime(path, (1, 1))
            self.assertTrue(main.crash_log_is_historical(path, time.time()))
            os.utime(path, (time.time() + 10, time.time() + 10))
            self.assertFalse(main.crash_log_is_historical(path, time.time()))
            self.assertFalse(main.crash_log_is_historical(
                os.path.join(tmp, "missing.log"), time.time()))
        finally:
            shutil.rmtree(tmp, True)

    def test_clipboard_sequence_zero_is_unavailable(self):
        """序号 0 表示接口没取到，不能当成“没变化”把剪贴板永久跳过。"""
        self.assertEqual(main._valid_clipboard_sequence(42), 42)
        self.assertIsNone(main._valid_clipboard_sequence(0))
        self.assertIsNone(main._valid_clipboard_sequence(None))
        self.assertIsNone(main._valid_clipboard_sequence("bad"))

    def test_domain_font_and_text_width_are_cached(self):
        """领域时钟 22fps 重绘，不能每帧新建 QFont / QFontMetrics。"""
        f1 = main.domain._font("Consolas", 66, True, spacing=2)
        f2 = main.domain._font("Consolas", 66, True, spacing=2)
        self.assertIs(f1, f2)
        self.assertEqual(main.domain._text_width(f1, "12:34"),
                         main.domain._text_width(f2, "12:34"))

    def test_startup_line_does_not_repeat_back_to_back(self):
        old_hist = main.CFG.get("startup_history")
        old_last = main.CFG.get("startup_last")
        try:
            main.CFG["startup_history"] = {}
            main.CFG.pop("startup_last", None)
            lines = [main.startup_line() for _ in range(12)]
            for a, b in zip(lines, lines[1:]):
                self.assertNotEqual(a, b)
        finally:
            if old_hist is None:
                main.CFG.pop("startup_history", None)
            else:
                main.CFG["startup_history"] = old_hist
            if old_last is None:
                main.CFG.pop("startup_last", None)
            else:
                main.CFG["startup_last"] = old_last

    def test_request_stop_suppresses_worker_emit(self):
        got = []
        w = main.PresenceReplyWorker("t", "x", [])
        w.done.connect(got.append)
        w.request_stop()
        w._say("不该发出去")
        self.assertEqual(got, [])

    def test_log_tail_cache_sees_appended_lines(self):
        import json as _json
        d = tempfile.mkdtemp(prefix="xy_tail_")
        path = os.path.join(d, "action.log")
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(_json.dumps({"time": "t1", "action": "a"}) + "\n")
            rows = main._tail_records(path, 4096)
            self.assertEqual(len(rows), 1)
            with open(path, "a", encoding="utf-8") as f:
                # 与第一行等长：只有纳秒级 mtime 变了，缓存也必须失效
                f.write(_json.dumps({"time": "t2", "action": "b"}) + "\n")
            rows = main._tail_records(path, 4096)
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[-1]["action"], "b")
        finally:
            main._LOG_TAIL_CACHE.clear()
            shutil.rmtree(d, ignore_errors=True)

    def test_chat_log_is_capped(self):
        win = main.ChatWindow(self.pet)
        win._log = []
        win.view.clear()
        for i in range(260):
            win.append_sys("m%d" % i)
        self.assertEqual(len(win._log), win.LOG_MAX)
        self.assertEqual(win._log[-1][1], "m259")
        self.assertEqual(win._log[0][1], "m60")
        win.shutdown()
        win.deleteLater()
        self.app.processEvents()

    def test_chat_history_is_capped(self):
        win = main.ChatWindow(self.pet)
        win.history = []
        for i in range(60):
            win.history.append({"role": "user", "content": "u%d" % i})
            win.history.append({"role": "assistant", "content": "a%d" % i})
        win._trim_history()
        self.assertLessEqual(len(win.history), win.HISTORY_MAX)
        self.assertEqual(win.history[0]["role"], "user")
        self.assertEqual(win.history[-1]["content"], "a59")
        win.shutdown()
        win.deleteLater()
        self.app.processEvents()

    def test_chat_worker_does_not_send_current_message_twice(self):
        hist = [
            {"role": "user", "content": "上一句"},
            {"role": "assistant", "content": "上一条回复"},
            {"role": "user", "content": "这句是当前消息"},
        ]
        trimmed = main.trim_current_from_history(hist, "这句是当前消息")
        self.assertEqual(len(trimmed), 2)
        self.assertEqual(trimmed[-1]["content"], "上一条回复")
        # 末尾不是同一句时不能误删上下文
        self.assertEqual(main.trim_current_from_history(hist, "另一句"), hist)
        self.assertEqual(main.trim_current_from_history([], "空历史"), [])

    def test_diary_falls_back_when_material_thin(self):
        fallback = ("今天零零碎碎记了几笔：主人先做五分钟，又起身喝了口水，"
                    "我就在旁边陪着，看他慢慢把桌上的事一件件做完。")
        with mock.patch.object(pet_diary_store, "diary_day_material", return_value=""), \
                mock.patch.object(pet_diary_store, "diary_log_fallback", return_value=fallback), \
                mock.patch.object(pet_diary_store, "diary_ai_save") as save:
            text, reason = pet_diary_store.diary_ai_compose("2026-11-22")
        self.assertEqual(text, fallback)
        self.assertEqual(reason, "")
        save.assert_called_once_with("2026-11-22", fallback)

    def test_diary_rejects_cutoff_and_too_short_text(self):
        self.assertFalse(main.diary_text_ok("今天陪着主人忙了好一阵，他总念叨“先做五分钟"))
        self.assertFalse(main.diary_text_ok("今天很忙。"))
        self.assertTrue(main.diary_text_ok(
            "今天陪着主人忙了好一阵，中间他停下来喝了口水。"
            "我在旁边看着，觉得这样慢慢把一天过完也很好。"))

    def test_chat_greeting_cycles_before_repeating(self):
        self.pet._chat_greet_i = -1
        seen = []
        for _ in range(5):
            win = main.ChatWindow(self.pet)
            seen.append(win._log[0][1])
            win.shutdown()
            win.deleteLater()
            self.app.processEvents()
        self.assertEqual(len(set(seen)), 5)
        win = main.ChatWindow(self.pet)
        self.assertEqual(win._log[0][1], seen[0])
        win.shutdown()
        win.deleteLater()
        self.app.processEvents()

    def test_macro_recorder_caps_events(self):
        rec = main.macros.MacroRecorder()
        rec._events = [{"t": 0}] * main.macros.MAX_EVENTS
        rec._add({"t": 1})
        self.assertTrue(rec._stop)
        self.assertEqual(len(rec._events), main.macros.MAX_EVENTS)

    def test_tutor_window_builds(self):
        self.assertEqual(main.TutorDialog.__module__, "tutor_ui")
        self._make(main.TutorDialog)

    def test_tutor_close_stops_workers(self):
        class _Worker:
            def __init__(self):
                self.running = True
                self.waited = False
                self.terminated = False
                self.deleted = False

            def isRunning(self):
                return self.running

            def wait(self, ms=0):
                self.waited = True

            def terminate(self):
                self.terminated = True
                self.running = False

            def deleteLater(self):
                self.deleted = True

        win = main.TutorDialog(self.pet)
        workers = [_Worker(), _Worker(), _Worker()]
        win.worker, win.ask_worker, win.note_worker = workers
        win.close()
        self.app.processEvents()
        for w in workers:
            self.assertTrue(w.waited)
            self.assertTrue(w.terminated)
            self.assertTrue(w.deleted)
        win.deleteLater()

    def test_chat_stopped_worker_is_retained(self):
        class _Signal:
            def connect(self, fn):
                self.fn = fn

        class _Worker:
            def __init__(self, running=True):
                self.finished = _Signal()
                self.running = running
                self.stop_requested = False
                self.terminated = False
                self.deleted = False

            def request_stop(self):
                self.stop_requested = True

            def isRunning(self):
                return self.running

            def wait(self, ms=0):
                return True

            def terminate(self):
                self.terminated = True
                self.running = False

            def deleteLater(self):
                self.deleted = True

        win = main.ChatWindow(self.pet)
        worker = _Worker()
        win.worker = worker
        win._retire_worker(worker)
        self.assertIn(worker, win._retired_workers)
        win._retired_worker_done(worker)
        self.assertNotIn(worker, win._retired_workers)
        self.assertTrue(worker.deleted)
        win.shutdown()
        win.deleteLater()

    def test_presence_interval_uses_config(self):
        worker = main.presence.PresenceWorker(45)
        self.assertEqual(worker._interval_for("Word 文档"), 45)
        self.assertEqual(worker._interval_for("Steam 游戏"), 300)
        worker.stop()

    def test_clipboard_read_aloud_uses_first_item(self):
        folder = tempfile.mkdtemp()
        try:
            store = main.extras.ClipStore(os.path.join(folder, "clip.json"), 3)
            store.push("这是一段用来测试朗读的剪贴板内容。")
            speaker = mock.Mock()
            speaker.cfg = {"tts_enabled": True, "tts_engine": "edge"}
            pet = mock.Mock()
            pet.speaker = speaker
            win = main.extras.ClipboardDialog(pet, store)
            win.lst.clearSelection()
            win.lst.setCurrentRow(-1)
            win.read_aloud()
            speaker.say.assert_called_once_with(
                "这是一段用来测试朗读的剪贴板内容。", interrupt=True, source="剪贴板朗读")
            win.close()
            win.deleteLater()
            self.app.processEvents()
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def test_simple_dialogs_build(self):
        for cls in (main.CostDialog, main.StickerDialog, main.DiaryDialog):
            self.assertEqual(cls.__module__, "simple_dialogs")
            self._make(cls)

    def test_diary_dialog_has_rewrite_button(self):
        """重写昨天收进日记窗：按钮在底部，点了就走主窗口那套重写逻辑。"""
        from PyQt5.QtWidgets import QPushButton
        win = main.DiaryDialog(self.pet)
        win.show()
        self.app.processEvents()
        labels = [b.text() for b in win.findChildren(QPushButton)]
        self.assertIn("重写昨天", labels)
        calls = []
        with mock.patch.object(self.pet, "rewrite_yesterday_diary",
                               create=True, side_effect=lambda: calls.append(1)):
            btn = next(b for b in win.findChildren(QPushButton) if b.text() == "重写昨天")
            btn.click()
            self.app.processEvents()
        self.assertEqual(len(calls), 1)
        win.close()
        win.deleteLater()
        self.app.processEvents()

    def test_diary_dialog_disconnects_rewrite_on_close(self):
        """重写还没跑完就关窗：回调要断开，不能碰已销毁的文本控件。"""
        from PyQt5.QtCore import QObject, pyqtSignal

        class _Worker(QObject):
            done = pyqtSignal(object)

        worker = _Worker()
        win = main.DiaryDialog(self.pet)
        win.show()
        self.app.processEvents()
        old_worker = getattr(self.pet, "diary_worker", None)

        def fake_rewrite():
            self.pet.diary_worker = worker

        try:
            with mock.patch.object(self.pet, "rewrite_yesterday_diary",
                                   create=True, side_effect=fake_rewrite):
                win.rewrite_yesterday()
            self.assertIs(win._rewrite_worker, worker)
            win.close()
            self.app.processEvents()
            self.assertIsNone(win._rewrite_worker)
            with mock.patch.object(win, "reload") as reload_mock:
                worker.done.emit(None)       # 关窗后再完成：不该再刷界面
                self.app.processEvents()
                reload_mock.assert_not_called()
        finally:
            self.pet.diary_worker = old_worker
            win.deleteLater()
            self.app.processEvents()

    def test_settings_persist_night_quiet(self):
        with mock.patch.dict(main.CFG, {}, clear=False):
            win = main.SettingsDialog(self.pet)
            win.cb_quiet.setChecked(False)
            win.tm_quiet_start.setTime(QTime(21, 30))
            win.tm_quiet_end.setTime(QTime(6, 45))
            self.assertTrue(win._persist())
            self.assertFalse(main.CFG["quiet_on"])
            self.assertEqual(main.CFG["quiet_start"], "21:30")
            self.assertEqual(main.CFG["quiet_end"], "06:45")
            win.close()
            win.deleteLater()
            self.app.processEvents()

    def test_custom_api_preset_stays_custom(self):
        with mock.patch.dict(main.CFG, {
                "api_base": "https://api.example.com/v1",
                "api_key": "sk-test-123456",
                "api_model": "custom-model",
                "api_preset": "__custom__"}, clear=False):
            win = main.SettingsDialog(self.pet)
            self.assertEqual(win.cb_preset.currentData()[0], "__custom__")
            self.assertEqual(win.ed_base.text(), "https://api.example.com/v1")
            self.assertTrue(win.lb_key_tip.isHidden())
            win.cb_preset.setCurrentIndex(0)
            self.assertFalse(win.lb_key_tip.isHidden())
            win.cb_preset.setCurrentIndex(2)
            win._mark_custom_preset()
            self.assertEqual(win.cb_preset.currentData()[0], "__custom__")
            with mock.patch.object(main.settings_ui, "save_cfg"):
                win.ed_base.setText("https://custom.example/v1")
                win.ed_key.setText("sk-custom")
                win.ed_model.setText("custom")
                win._mark_custom_preset()
                self.assertTrue(win._persist())
                self.assertEqual(main.CFG["api_preset"], "__custom__")
                again = main.SettingsDialog(self.pet)
                self.assertEqual(again.cb_preset.currentData()[0], "__custom__")
                self.assertEqual(again.ed_base.text(), "https://custom.example/v1")
                again.close()
                again.deleteLater()
                self.app.processEvents()
            win.close()
            win.deleteLater()
            self.app.processEvents()

    def test_test_api_does_not_block_ui(self):
        """点「测试接口」必须立刻返回，结果靠轮询补上（模拟模型名核对也慢）。"""
        class _Resp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return ('{"choices": [{"message": {"content": "你好呀"}}], '
                        '"usage": {"completion_tokens": 5}}').encode("utf-8")

        def _slow_fix(*a, **k):
            time.sleep(0.4)
            return "spark-x2.6-4b"

        with mock.patch.dict(main.CFG, {
                "api_base": "https://api.example.com/v1",
                "api_key": "sk-test-123456",
                "api_model": "spark-x2.6-4B"},
                clear=False):
            win = main.SettingsDialog(self.pet)
            win.show()
            self.app.processEvents()
            with mock.patch.object(main.settings_ui, "resolve_model_id",
                                   create=True, side_effect=_slow_fix), \
                    mock.patch("urllib.request.urlopen", return_value=_Resp()):
                t0 = time.time()
                win._test_api()
                elapsed = time.time() - t0
                self.assertLess(elapsed, 0.3,
                                "测试接口又卡在界面线程了：%.2fs" % elapsed)
                deadline = time.time() + 3
                while time.time() < deadline and "能通" not in win.lb_test.text():
                    self.app.processEvents()
                    time.sleep(0.05)
            self.assertIn("能通", win.lb_test.text())
            self.assertEqual(win.ed_model.text(), "spark-x2.6-4b")
            win.close()
            win.deleteLater()
            self.app.processEvents()

    def test_settings_has_no_horizontal_overflow(self):
        win = main.SettingsDialog(self.pet)
        win.show()
        self.app.processEvents()
        self.assertEqual(win.scroll.horizontalScrollBar().maximum(), 0)
        self.assertLessEqual(win.scroll.widget().minimumSizeHint().width(),
                             win.scroll.viewport().width())
        win.close()
        win.deleteLater()
        self.app.processEvents()

    def test_quick_panel_layout_fits_fixed_width(self):
        win = main.QuickPanelDialog(self.pet)
        win.show()
        self.app.processEvents()
        self.assertLessEqual(win.layout().minimumSize().width(), win.width())
        win.close()
        win.deleteLater()
        self.app.processEvents()

    def test_system_tools_bind_after_split(self):
        for name in ("clean_memory", "on_local_tick", "top_memory", "on_mem_tick",
                     "announce_system_status", "_tool_get_system_status"):
            self.assertTrue(callable(getattr(main.PetWindow, name)),
                            "PetWindow.%s 拆分后未绑定" % name)
        self.assertTrue(callable(main.system_tools.build))

    def test_quick_panel_status_only_reads_system(self):
        self.assertEqual(main.QuickPanelDialog.__module__, "quick_panel")
        win = main.QuickPanelDialog(self.pet)
        self.pet.run_ai_tool = mock.Mock(return_value="CPU 3%；内存 40%；C盘剩余 20GB")
        win._status()
        self.assertEqual(win.lb_msg.text(), "CPU 3%；内存 40%；C盘剩余 20GB")
        self.pet.run_ai_tool.assert_called_once_with("get_system_status", {})
        win.close()
        win.deleteLater()
        self.app.processEvents()

    def test_notes_and_memory_dialogs_after_split(self):
        self.assertEqual(main.NotesDialog.__module__, "memory_ui")
        self.assertEqual(main.MemoryDialog.__module__, "memory_ui")
        notes = main.NotesDialog(self.pet)
        self.assertTrue(notes.lst is not None)
        memory = main.MemoryDialog(self.pet)
        self.assertTrue(memory.ed.toPlainText() is not None)
        for win in (notes, memory):
            win.close()
            win.deleteLater()
        self.app.processEvents()

    def test_scene_dialogs_after_split(self):
        self.assertEqual(main.SceneDialog.__module__, "scene_ui")
        self.assertEqual(main.SceneRunnerDialog.__module__, "scene_ui")
        picker = main.SceneDialog(self.pet)
        picker.show()
        self.app.processEvents()
        self.assertGreater(picker.lb_status.text(), "")
        runner = main.SceneRunnerDialog(self.pet, {"title": "测试场景", "steps": []})
        for win in (picker, runner):
            win.close()
            win.deleteLater()
        self.app.processEvents()

    def test_guide_and_task_center_after_split(self):
        self.assertEqual(main.GuideDialog.__module__, "task_ui")
        self.assertEqual(main.TaskCenterDialog.__module__, "task_ui")
        guide = main.GuideDialog(self.pet)
        self.assertTrue(guide.width() > 0)
        task = main.TaskCenterDialog(self.pet)
        self.assertTrue(task.detail.toPlainText() is not None)
        for win in (guide, task):
            win.close()
            win.deleteLater()
        self.app.processEvents()

    def test_workshop_and_chat_assistant_after_split(self):
        self.assertEqual(main.AssetWorkshopDialog.__module__, "workshop_ui")
        self.assertEqual(main.ChatAssistantDialog.__module__, "chat_assistant_ui")
        old_sprites = self.pet.sprites
        fake = mock.Mock()
        fake._frame_set.return_value = {"idle"}
        fake.scaled.return_value = QPixmap(20, 20)
        self.pet.sprites = fake
        try:
            workshop = main.AssetWorkshopDialog(self.pet)
        finally:
            self.pet.sprites = old_sprites
        chat = main.ChatAssistantDialog(self.pet)
        self.assertEqual(len(chat.reply_boxes), 3)
        for win in (workshop, chat):
            win.close()
            win.deleteLater()
        self.app.processEvents()

    def test_chat_worker_stop_closes_response(self):
        class _Resp:
            def __init__(self):
                self.closed = False

            def close(self):
                self.closed = True

        worker = main.ChatWorker({}, "你好", [])
        resp = _Resp()
        worker._response = resp
        worker.request_stop()
        self.assertTrue(worker._stop)
        self.assertTrue(resp.closed)

    def test_shutdown_workers_is_safe_with_empty_pet(self):
        class _Dummy:
            _quitting = False
            _chat = None

            def __init__(self):
                self.calls = []

            def _stop_presence(self, *a, **k):
                self.calls.append("presence")

            def _stop_retired_presence(self):
                self.calls.append("retired")

            def _stop_presence_reply(self):
                self.calls.append("reply")

            def _stop_text_workers(self):
                self.calls.append("text")

        pet = _Dummy()
        main.PetWindow._shutdown_workers(pet)
        self.assertTrue(pet._quitting)
        self.assertEqual(pet.calls, ["presence", "retired", "reply", "text"])

    def test_quit_path_hides_tray_and_calls_qapp_quit(self):
        class _Tray:
            hidden = False

            def hide(self):
                self.hidden = True

        class _FakeApp:
            quit_called = False

            @staticmethod
            def quit():
                _FakeApp.quit_called = True

        class _Dummy:
            _quitting = False
            domain_ctrl = None
            hotkey = None
            macro_rec = None
            macro_player = None

            def __init__(self):
                self.tray = _Tray()
                self.closed = False

            def save_pos(self):
                pass

            def _shutdown_workers(self):
                self.closed = True

        pet = _Dummy()
        with mock.patch.object(main, "QApplication", _FakeApp), \
                mock.patch.object(pet_lifecycle_mixin, "QApplication", _FakeApp), \
                mock.patch.object(main, "_flush_cfg", lambda: None), \
                mock.patch.object(pet_lifecycle_mixin, "_flush_cfg", lambda: None), \
                mock.patch.object(main.local_llm, "stop_local_model", lambda: None):
            main.PetWindow.quit(pet)
        self.assertTrue(pet.closed)
        self.assertTrue(pet.tray.hidden)
        self.assertTrue(_FakeApp.quit_called)

    def test_health_window_builds(self):
        self.assertEqual(main.HealthLogDialog.__module__, "health_ui")
        self._make(main.HealthLogDialog)

    def test_state_only_save_skips_config_rewrite(self):
        """生活片段/拖动位置只改运行状态时，不该反复重写 config 和三份备份。"""
        tmp = tempfile.mkdtemp(dir=_TMP)
        old_paths = (pet_config_store.CFG_PATH, pet_config_store.STATE_PATH,
                     main.CFG_PATH, main.STATE_PATH)
        old_cfg = dict(main.CFG)
        old_last = main._CFG_LAST_SETTINGS[0]
        old_dirty = main._CFG_DIRTY[0]
        try:
            cfg_path = os.path.join(tmp, "config.json")
            state_path = os.path.join(tmp, "state.json")
            pet_config_store.CFG_PATH = main.CFG_PATH = cfg_path
            pet_config_store.STATE_PATH = main.STATE_PATH = state_path
            main.CFG.clear()
            main.CFG.update({"theme": "default", "life_seen": ["a"]})
            main._CFG_LAST_SETTINGS[0] = None
            main._CFG_DIRTY[0] = True
            main._flush_cfg()
            first_mtime = os.stat(main.CFG_PATH).st_mtime_ns
            with open(main.CFG_PATH, encoding="utf-8") as f:
                old_settings = f.read()
            self.assertNotIn("life_seen", old_settings)

            time.sleep(0.02)
            main.CFG["life_seen"] = ["a", "b"]
            main._CFG_DIRTY[0] = True
            main._flush_cfg()
            self.assertEqual(os.stat(main.CFG_PATH).st_mtime_ns, first_mtime)
            with open(main.STATE_PATH, encoding="utf-8") as f:
                self.assertIn('"b"', f.read())

            # 拖桌宠/换缩放只更新坐标与位置档案，也不该碰 config.json
            main.CFG["x"], main.CFG["y"] = 1658, 778
            main.CFG["height"] = 324
            main.CFG["pos_profiles"] = {"DISPLAY1|1920x1080|1.0": {"rx": 100}}
            main._CFG_DIRTY[0] = True
            main._flush_cfg()
            self.assertEqual(os.stat(main.CFG_PATH).st_mtime_ns, first_mtime)
            with open(main.STATE_PATH, encoding="utf-8") as f:
                state = f.read()
            self.assertIn('"pos_profiles"', state)
            self.assertIn('"x": 1658', state)

            main.CFG["theme"] = "pink"
            main._CFG_DIRTY[0] = True
            main._flush_cfg()
            self.assertNotEqual(os.stat(main.CFG_PATH).st_mtime_ns, first_mtime)
        finally:
            (pet_config_store.CFG_PATH, pet_config_store.STATE_PATH,
             main.CFG_PATH, main.STATE_PATH) = old_paths
            main.CFG.clear()
            main.CFG.update(old_cfg)
            main._CFG_LAST_SETTINGS[0] = old_last
            main._CFG_DIRTY[0] = old_dirty
            shutil.rmtree(tmp, True)

    def test_resolution_change_keeps_relative_position(self):
        old_geo = QRect(0, 0, 1920, 1080)
        new_geo = QRect(0, 0, 1280, 720)
        old_sig = ((0, 0, 1920, 1080, 0, 0, 1920, 1040, 1.0),)
        found = main._screen_geometry_from_signature(old_sig, QPoint(1800, 1000))
        self.assertEqual((found.width(), found.height()), (1920, 1080))
        x, y = main.map_relative_pos(1658, 778, 256, 324, old_geo, new_geo)
        self.assertEqual((x, y), (884, 285))

    def test_fullscreen_non_video_window_is_not_media(self):
        """最大化写文档/用桌面助手不能被当成视频，否则生活片段永远不出现。"""
        self.assertFalse(main.PetWindow._video_window_evidence(
            "doubao.exe", "小羽扫描 - 豆包"))
        self.assertFalse(main.PetWindow._video_window_evidence(
            "chrome.exe", "豆包 - Google Chrome"))
        self.assertTrue(main.PetWindow._video_window_evidence("vlc.exe", ""))
        self.assertTrue(main.PetWindow._video_window_evidence(
            "chrome.exe", "某视频 - YouTube"))

    def test_clipboard_sequence_unchanged_skips_text_read(self):
        """剪贴板序号没变时，不该每 0.9 秒去 OpenClipboard 取一次文本。"""
        class FakePet:
            _clip_seq = 42
            _clip_last = "old"

            @staticmethod
            def _clipboard_sequence():
                return 42

        old = (main.CFG.get("clip_system"), main.CFG.get("clip_on"), main.CFG.get("consent_clip"))
        main.CFG["clip_system"] = False
        main.CFG["clip_on"] = True
        main.CFG["consent_clip"] = True
        try:
            clip = mock.MagicMock()
            with mock.patch.object(main.QApplication, "clipboard", return_value=clip):
                main.PetWindow.on_clip_tick(FakePet())
            clip.text.assert_not_called()
        finally:
            main.CFG["clip_system"], main.CFG["clip_on"], main.CFG["consent_clip"] = old

    def test_clipboard_sequence_unavailable_falls_back_to_text(self):
        """老系统/接口失败拿不到序号时，仍要退回文本比对，不能漏掉复制内容。"""
        class FakePet:
            _clip_seq = None
            _clip_last = "old"
            clip = mock.MagicMock()

            @staticmethod
            def _clipboard_sequence():
                return None

        old = (main.CFG.get("clip_system"), main.CFG.get("clip_on"), main.CFG.get("consent_clip"))
        main.CFG["clip_system"] = False
        main.CFG["clip_on"] = True
        main.CFG["consent_clip"] = True
        try:
            clip = mock.MagicMock()
            clip.text.return_value = "新复制的内容"
            with mock.patch.object(main.QApplication, "clipboard", return_value=clip):
                main.PetWindow.on_clip_tick(FakePet())
            clip.text.assert_called_once()
        finally:
            main.CFG["clip_system"], main.CFG["clip_on"], main.CFG["consent_clip"] = old

    def test_clipboard_unavailable_first_tick_only_sets_baseline(self):
        """拿不到序号时，启动前已有的剪贴板内容不能被当成“刚复制”写进历史。"""
        class FakePet:
            _clip_seq = None
            _clip_last = ""
            _clip_ready = False
            clip = mock.MagicMock()

            @staticmethod
            def _clipboard_sequence():
                return None

        old = (main.CFG.get("clip_system"), main.CFG.get("clip_on"), main.CFG.get("consent_clip"))
        main.CFG["clip_system"] = False
        main.CFG["clip_on"] = True
        main.CFG["consent_clip"] = True
        try:
            clip = mock.MagicMock()
            clip.text.return_value = "启动前就有的内容"
            pet = FakePet()
            with mock.patch.object(main.QApplication, "clipboard", return_value=clip):
                main.PetWindow.on_clip_tick(pet)
            pet.clip.push.assert_not_called()
            self.assertTrue(pet._clip_ready)
            self.assertEqual(pet._clip_last, "启动前就有的内容")
        finally:
            main.CFG["clip_system"], main.CFG["clip_on"], main.CFG["consent_clip"] = old

    def test_fullscreen_rect_must_cover_its_own_monitor(self):
        """副屏全屏、偏移大窗、高 DPI 缩放下都不能只靠“宽高够大”判全屏。"""
        self.assertTrue(main._rect_covers_monitor(
            (0, 0, 1920, 1080), (0, 0, 1920, 1080)))
        self.assertTrue(main._rect_covers_monitor(
            (1920, 0, 3840, 1080), (1920, 0, 3840, 1080)))
        # 尺寸很大但整体偏出屏幕，不是全屏
        self.assertFalse(main._rect_covers_monitor(
            (100, 100, 2020, 1180), (0, 0, 1920, 1080)))
        # 1700×900 在 1920×1080 上只是大窗，不是全屏
        self.assertFalse(main._rect_covers_monitor(
            (0, 0, 1700, 900), (0, 0, 1920, 1080)))
        # 边框/阴影带来的几像素误差仍算全屏
        self.assertTrue(main._rect_covers_monitor(
            (2, 2, 1918, 1078), (0, 0, 1920, 1080)))

    def test_settings_window_builds(self):
        self.assertEqual(main.SettingsDialog.__module__, "settings_ui")
        win = self._make(main.SettingsDialog)
        self.assertTrue(hasattr(win, "cb_mode"))

    def test_quick_panel_builds(self):
        self._make(main.QuickPanelDialog)

    def test_guide_builds(self):
        self._make(main.GuideDialog)

    def test_about_builds(self):
        from unittest import mock
        with mock.patch.object(main.pet_update, "check_update",
                               return_value={"ok": False}):
            win = main.AboutDialog(self.pet, "测试信息")
            win.show()
            self.app.processEvents()
            self.assertTrue(win.isVisible())
            win.close()
            self.app.processEvents()
            win.deleteLater()
            self.app.processEvents()

    def test_about_update_tooltip_keeps_percent_appdata(self):
        from unittest import mock
        with mock.patch.object(main.pet_update, "check_update",
                               return_value={"ok": False}):
            win = main.AboutDialog(self.pet, "测试信息")
            win._on_update_result({
                "ok": True, "newer": True, "latest": "9.9.9",
                "url": "https://example.com/pet.zip", "sha256": "a" * 64,
                "notes": ""})
            tip = win.btn_stage.toolTip()
            self.assertIn("%APPDATA%", tip)
            self.assertIn("9.9.9", tip)
            self.assertFalse(win.btn_stage.isHidden())
            self.assertFalse(win.btn_verify.isHidden())
            win.close()
            win.deleteLater()
            self.app.processEvents()

    def test_drawn_box_cache_reuses_same_frame(self):
        pet = QWidget()
        pet.resize(20, 20)
        pet._drawn_box_cache = {}
        pet.face = "idle"
        pet.sway_phase = 0
        pet.flip = False
        pet.theme = "default"
        pet.edge_mode = None
        pet.edge_side = None
        pet.wing_angle = 0
        pet.wing_draw_dy = 0
        pet.sprites = type("S", (), {"q_mode": False})()
        pm = QPixmap(20, 20)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.fillRect(5, 5, 10, 10, Qt.red)
        p.end()
        calls = []

        def draw():
            calls.append(1)
            return pm

        pet.draw_pixmap = draw
        r1 = main.PetWindow._drawn_box(pet)
        r2 = main.PetWindow._drawn_box(pet)
        self.assertEqual(len(calls), 1)
        self.assertEqual(r1, r2)
        pet.deleteLater()
        self.app.processEvents()

    def test_person_layer_cache_separates_different_source_frames(self):
        pet = QWidget()
        pet._person_cache = {}
        pet.theme = "default"
        pet.face = "idle"
        pet.flip = False
        pet.sway_phase = 0
        pet.sprites = type("S", (), {"q_mode": False})()
        pet.tint_layer = lambda pm: None
        pm1 = QPixmap(20, 20)
        pm1.fill(Qt.red)
        pm2 = QPixmap(20, 20)
        pm2.fill(Qt.blue)
        l1 = main.PetWindow._person_layer(pet, pm1)
        l2 = main.PetWindow._person_layer(pet, pm2)
        l3 = main.PetWindow._person_layer(pet, pm1)
        self.assertNotEqual(l1.toImage().pixelColor(0, 0).rgb(),
                            l2.toImage().pixelColor(0, 0).rgb())
        self.assertIs(l1, l3)
        pet.deleteLater()
        self.app.processEvents()

    def test_presence_stop_retires_running_worker(self):
        class _Signal:
            def connect(self, fn):
                self.fn = fn

        class _Worker:
            def __init__(self):
                self.finished = _Signal()
                self.deleted = False
                self.stopped = None

            def stop(self, wait_ms=0, force=False):
                self.stopped = (wait_ms, force)
                return True

            def deleteLater(self):
                self.deleted = True

        pet = type("P", (), {})()
        worker = _Worker()
        pet._presence = worker
        pet._presence_retired = []
        pet._quitting = True
        main.PetWindow._stop_presence(pet)
        self.assertIsNone(pet._presence)
        self.assertIn(worker, pet._presence_retired)
        main.PetWindow._on_presence_retired(pet, worker)
        self.assertNotIn(worker, pet._presence_retired)
        self.assertTrue(worker.deleted)

    def test_presence_reply_is_single_flight(self):
        class _Worker:
            def __init__(self, running=True):
                self.running = running
                self.terminated = False
                self.waited = False
                self.deleted = False

            def isRunning(self):
                return self.running

            def terminate(self):
                self.terminated = True
                self.running = False

            def wait(self, ms=0):
                self.waited = True

            def deleteLater(self):
                self.deleted = True

        pet = type("P", (), {})()
        worker = _Worker(running=True)
        pet._presence_worker = worker
        self.assertFalse(main.PetWindow._start_presence_reply(
            pet, "标题", "正文", [], 90))
        main.PetWindow._stop_presence_reply(pet)
        self.assertIsNone(pet._presence_worker)
        self.assertTrue(worker.terminated)
        self.assertTrue(worker.waited)
        self.assertTrue(worker.deleted)

    def test_edge_assets_are_lazy(self):
        sprites = main.Sprites(main.ASSET_DIR)
        self.assertIsNone(sprites.head)
        self.assertIsNone(sprites.peek)
        self.assertIsNone(sprites.wing)
        self.assertIsNone(sprites.q_peek)
        self.assertIsNotNone(sprites.ensure_head())
        self.assertIsNotNone(sprites.ensure_peek())
        self.assertIsNotNone(sprites.ensure_wing())
        self.assertIsNotNone(sprites.ensure_q_peek())

    def test_q_pose_variants_deferred_until_q_mode(self):
        sprites = main.Sprites(main.ASSET_DIR)
        self.assertNotIn("pose_tiptoe", sprites.q_frames)
        self.assertNotIn("walk_a", sprites.q_frames)
        sprites.set_q_mode(True)
        self.assertIn("pose_tiptoe", sprites.q_frames)
        self.assertIn("walk_a", sprites.q_frames)
        self.assertFalse(sprites.content_box(200).isNull())

    def test_content_box_reuses_remembered_box(self):
        sprites = main.Sprites(main.ASSET_DIR)
        box = sprites.content_box(200)
        sprites.box_cache.clear()
        sprites.remember_box(200, box)
        self.assertIs(sprites.content_box(200), box)

    def test_q_eye_variant_is_lazy(self):
        sprites = main.Sprites(main.ASSET_DIR)
        sprites.set_q_mode(True)
        self.assertNotIn("eye_left", sprites.q_frames)
        pm = sprites.scaled("eye_left", 200)
        self.assertFalse(pm.isNull())
        self.assertIn("eye_left", sprites.q_frames)

    def test_cfg_schema_flags_bad_values(self):
        issues = main.validate_cfg({"focus_min": "x", "quiet_start": 123,
                                    "hotkeys": []})
        self.assertTrue(any("focus_min" in x for x in issues))
        self.assertTrue(any("quiet_start" in x for x in issues))
        self.assertTrue(any("hotkeys" in x for x in issues))
        self.assertIn("domain_enabled", main.CFG_RETIRED_KEYS)
        self.assertIn("dnd_night", main.CFG_RETIRED_KEYS)
        self.assertIn("dnd_auto", main.CFG_RETIRED_KEYS)

    def test_run_off_main_returns_and_times_out(self):
        self.assertEqual(main.run_off_main(lambda: "ok", timeout=5), "ok")
        self.assertIn("超过", main.run_off_main(lambda: time.sleep(1.0), timeout=0.2))

    def test_link_and_cost_core_after_split(self):
        self.assertEqual(main.find_link.__module__, "link_core")
        text = "复制打开抖音，看看【小羽的作品】 https://v.douyin.com/abc123/ 直接观看视频"
        self.assertEqual(main.find_link(text), "https://v.douyin.com/abc123/")
        self.assertEqual(main.url_site("https://v.douyin.com/abc123/"), "抖音")
        self.assertEqual(main.share_hint(text), "小羽")
        self.assertEqual(main.cost_text.__module__, "cost_core")
        tmp = tempfile.mkdtemp(prefix="xy_cost_")
        old_path = main.cost_core.COST_PATH
        try:
            main.cost_core.COST_PATH = os.path.join(tmp, "cost.json")
            main.cost_record(10, 5, model="test", local=True)
            out = main.cost_text()
            self.assertIn("今日 1 次", out)
            self.assertIn("没填单价", out)
        finally:
            main.cost_core.COST_PATH = old_path
            shutil.rmtree(tmp, True)

    def test_pet_entry_mixin_after_split(self):
        self.assertIn("PetEntryMixin", [c.__name__ for c in main.PetWindow.__mro__])
        for name in ("open_chat", "open_settings", "open_prompts",
                     "toggle_sleep", "reset_reminders"):
            self.assertEqual(getattr(main.PetWindow, name).__module__, "pet_entry_mixin")
        self.assertIn("wake_preloaded", main.PetWindow.__dict__)

    def test_ten_module_level_blocks_after_split(self):
        groups = {
            "pet_cache_core": ("_lru_put",),
            "pet_tts_cache": ("clean_tts_cache",),
            "pet_model_status": ("model_status_text",),
            "pet_action_history": ("clear_action_history",),
            "pet_logging_core": ("log_action", "read_action_log"),
            "pet_diary_store": ("diary_ai_compose", "DiaryComposeWorker"),
            "pet_tutor_helpers": ("tutor_load", "tutor_parse_plan"),
            "pet_ui_metrics": ("dialog_size",),
            "pet_system_state": ("system_volume_text",),
        }
        for mod, names in groups.items():
            for name in names:
                self.assertEqual(getattr(main, name).__module__, mod, name)
        self.assertTrue(main.PROMPT_SPECS)
        self.assertIn("startup", main.DEFAULT_PROMPTS)
        self.assertTrue(main.PERSONA_LINES.get("greet"))

    def test_composition_and_launcher_after_split(self):
        import pet_launcher
        import pet_qq_targets
        import pet_runtime_paths
        import pet_sprites_bind
        import pet_voice_data
        self.assertEqual(main.PetWindow.__module__, "pet_window")
        self.assertEqual(main.main.__module__, "pet_launcher")
        self.assertEqual(main.APP_DIR, pet_runtime_paths.APP_DIR)
        self.assertEqual(main.PET_NAME, pet_runtime_paths.PET_NAME)
        self.assertIs(main.QQ_CANDIDATES, pet_qq_targets.QQ_CANDIDATES)
        self.assertIs(main.EDGE_VOICES, pet_voice_data.EDGE_VOICES)
        self.assertEqual(main.Sprites, pet_sprites_bind.sprites.Sprites)
        self.assertTrue(callable(pet_launcher.main))
        self.assertIn("wake_preloaded", main.PetWindow.__dict__)
        with open(main.__file__, encoding="utf-8") as f:
            entry = f.read()
        self.assertLessEqual(len(entry.splitlines()), 30)
        self.assertIn("pet_app.build(globals())", entry)
        self.assertNotIn("class PetWindow", entry)
        import ast
        tree = ast.parse(entry)
        mods = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                mods.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                mods.add(node.module.split(".")[0])
        self.assertEqual(mods, {"sys", "pet_ocr_worker", "pet_app"})
        pet_dir = os.path.dirname(os.path.abspath(main.__file__))
        for name in ("pet_boot_core.py", "pet_boot_ui.py", "pet_boot_wire.py"):
            with open(os.path.join(pet_dir, name), encoding="utf-8") as f:
                self.assertLessEqual(len(f.read().splitlines()), 40, name)
        for name in ("pet_boot_storage.py", "pet_boot_data.py",
                     "pet_boot_runtime.py", "pet_boot_config.py",
                     "pet_boot_memory.py", "pet_boot_view.py",
                     "pet_boot_persona.py", "pet_boot_workers.py",
                     "pet_boot_brain.py", "pet_boot_late.py",
                     "pet_boot_dialogs.py", "pet_boot_dialogs_basic.py",
                     "pet_boot_dialogs_extra.py", "pet_boot_mixins.py",
                     "pet_boot_mixins_core.py", "pet_boot_mixins_entry.py",
                     "pet_app_deps_std.py", "pet_app_deps_core.py",
                     "pet_app_deps_base.py", "pet_app_deps_qt.py",
                     "pet_app_deps_runtime.py", "pet_app_deps_ui.py",
                     "pet_app_deps_features.py", "pet_app_deps_mixins.py",
                     "pet_model_status.py", "pet_action_history.py"):
            self.assertTrue(os.path.exists(os.path.join(pet_dir, name)), name)

    def test_ten_more_module_level_blocks_after_split(self):
        groups = {
            "pet_startup_info": ("crash_log_is_historical",),
            "pet_asset_pak": ("asset_bytes", "asset_pixmap", "app_icon"),
            "pet_config_store": ("load_cfg", "save_cfg", "_flush_cfg"),
            "pet_win_input": ("_keyboard_down_keys",),
            "pet_chat_history": ("trim_current_from_history",),
            "pet_vosk_model": ("_ascii_model_dir", "_load_vosk_model"),
            "pet_crash_boot": ("_write_crash", "_install_crash_hook"),
        }
        for mod, names in groups.items():
            for name in names:
                self.assertEqual(getattr(main, name).__module__, mod, name)
        import pet_ocr_worker
        import pet_scene_cards
        import pet_ui_styles
        self.assertTrue(callable(pet_ocr_worker.run_if_requested))
        self.assertIs(main.SCENE_CARDS, pet_scene_cards.SCENE_CARDS)
        self.assertEqual(main.STYLE_CHAT, pet_ui_styles.STYLE_CHAT)
        self.assertTrue(main.HOTKEY_ACTIONS)

    def test_another_ten_pet_mixins_after_split(self):
        groups = {
            "pet_init_mixin": ("__init__",),
            "pet_chat_state_mixin": ("chat", "cloud_available", "remember_from_text"),
            "pet_health_mixin": ("trim_visual_caches", "open_health_log", "show_sticker"),
            "pet_domain_mixin": ("_maybe_auto_domain", "handle_domain_text", "on_delegate_done"),
            "pet_shell_mixin": ("on_tray_activated", "ensure_on_screen", "showEvent"),
            "pet_settings_mixin": ("apply_settings", "apply_scale", "_clamp_pos"),
            "pet_mask_mixin": ("_warmup_sprites", "make_mask", "wing_box"),
            "pet_paint_mixin": ("paintEvent", "_aux_tick", "do_blink"),
            "pet_capture_mixin": ("open_annotator", "open_clipboard", "toggle_q_mode"),
            "pet_affinity_mixin": ("add_affinity", "wake_from_sleep", "on_tap"),
        }
        for mod, names in groups.items():
            self.assertTrue(hasattr(main, mod), mod)
            for name in names:
                obj = getattr(main.PetWindow, name)
                if isinstance(obj, property):
                    obj = obj.fget
                self.assertEqual(obj.__module__, mod, name)

    def test_ten_more_pet_mixins_after_split(self):
        groups = {
            "pet_reminder_mixin": ("_auto_dnd_reason", "on_reminder", "_restore_reminders"),
            "pet_win_tools_mixin": ("_visible_windows", "_focus_by_title", "_layout_by_title"),
            "pet_lifecycle_mixin": ("toggle_autostart", "show_about", "quit"),
            "pet_screen_mixin": ("_screen_signature", "_reflow_for_screen", "_startup_place"),
            "pet_draw_mixin": ("draw_pixmap", "set_face", "_person_layer"),
            "pet_behavior_mixin": ("update_look", "maybe_change_pose", "on_idle_check"),
            "pet_motion_mixin": ("walk_random", "move_to", "_teleport_jump"),
            "pet_drag_mixin": ("dropEvent", "mousePressEvent", "save_pos"),
            "pet_focus_mixin": ("focus_left_text", "start_focus_minutes", "end_focus"),
            "pet_edge_mixin": ("check_edge", "enter_cling", "edge_tick"),
        }
        for mod, names in groups.items():
            self.assertTrue(hasattr(main, mod), mod)
            for name in names:
                self.assertEqual(getattr(main.PetWindow, name).__module__, mod, name)

    def test_pet_voice_mixin_after_split(self):
        self.assertIn("PetVoiceMixin", [c.__name__ for c in main.PetWindow.__mro__])
        for name in ("toggle_voice_chat", "_sync_wake", "toggle_wake", "_on_wake_heard",
                     "voice_mute_minutes", "ptt_start", "_on_heard"):
            self.assertEqual(getattr(main.PetWindow, name).__module__, "pet_voice_mixin")
        self.assertTrue(callable(main.PetWindow._on_wake_fail))

    def test_pet_ai_tools_mixin_after_split(self):
        self.assertIn("PetAiToolsMixin", [c.__name__ for c in main.PetWindow.__mro__])
        for name in ("run_ai_tool", "_run_ai_tool", "_tool_open_app",
                     "_tool_set_reminder", "_tool_window_control", "_tool_qzone_publish"):
            self.assertEqual(getattr(main.PetWindow, name).__module__, "pet_ai_tools_mixin")
        self.assertEqual(main.PetWindow._tool_open_url(object(), {"url": "ftp://x"}),
                         "这个网址不安全，我只打开 http/https 的")

    def test_pet_feature_mixin_after_split(self):
        self.assertIn("PetFeatureMixin", [c.__name__ for c in main.PetWindow.__mro__])
        for name in ("open_memory", "open_tutor", "open_tasks", "open_diary",
                     "open_cost", "open_stickers", "open_game_site"):
            self.assertEqual(getattr(main.PetWindow, name).__module__, "pet_feature_mixin")

    def test_pet_care_mixin_after_split(self):
        self.assertIn("PetCareMixin", [c.__name__ for c in main.PetWindow.__mro__])
        for name in ("on_sense_tick", "on_music_tick", "on_care_tick", "_check_battery_alert"):
            self.assertEqual(getattr(main.PetWindow, name).__module__, "pet_care_mixin")

    def test_pet_life_mixin_after_split(self):
        self.assertIn("PetLifeMixin", [c.__name__ for c in main.PetWindow.__mro__])
        for name in ("on_life_tick", "life_draw", "_draw_prop"):
            self.assertEqual(getattr(main.PetWindow, name).__module__, "pet_life_mixin")

    def test_pet_presence_mixin_after_split(self):
        self.assertIn("PetPresenceMixin", [c.__name__ for c in main.PetWindow.__mro__])
        for name in ("_sync_presence", "_on_presence_context", "_say_presence_line"):
            self.assertEqual(getattr(main.PetWindow, name).__module__, "pet_presence_mixin")

    def test_pet_macro_mixin_after_split(self):
        self.assertIn("PetMacroMixin", [c.__name__ for c in main.PetWindow.__mro__])
        for name in ("start_macro_record", "run_macro", "stop_macro_play"):
            self.assertEqual(getattr(main.PetWindow, name).__module__, "pet_macro_mixin")

    def test_background_workers_after_split(self):
        self.assertEqual(main.LocalModelPrepWorker.__module__, "background_workers")
        self.assertEqual(main.DelegateWorker.__module__, "background_workers")
        import background_workers
        for name in ("local_llm", "desktop_ai", "log_action"):
            self.assertTrue(hasattr(background_workers, name), name)

    def test_tutor_workers_after_split(self):
        self.assertEqual(main.TutorPlanWorker.__module__, "tutor_workers")
        self.assertEqual(main.TutorAskWorker.__module__, "tutor_workers")
        self.assertEqual(main.TutorNoteWorker.__module__, "tutor_workers")
        import tutor_workers
        for name in ("llm_once", "tutor_parse_plan", "tutor_today", "TUTOR_DIR"):
            self.assertTrue(hasattr(tutor_workers, name), name)

    def test_chat_assist_worker_after_split(self):
        self.assertEqual(main.ChatAssistWorker.__module__, "chat_assist_worker")
        self.assertEqual(main._chat_ocr.__module__, "bubble_ui")
        self.assertEqual(main._assist_llm_text.__module__, "bubble_ui")
        self.assertEqual(main._to_int("风险3"), 3)
        self.assertIsNone(main._parse_json_obj("不是 JSON"))

    def test_ear_worker_after_split(self):
        self.assertEqual(main.EarWorker.__module__, "ear_worker")
        import ear_worker
        for name in ("MODEL_DIR", "audio_level", "softlog", "log_action",
                     "_ascii_model_dir", "_load_vosk_model"):
            self.assertTrue(hasattr(ear_worker, name), name)
        self.assertEqual(main.EarWorker.SILENCE_SEC, 0.45)

    def test_chat_worker_after_split(self):
        self.assertEqual(main.ChatWorker.__module__, "chat_worker")
        import chat_worker
        for name in ("softlog", "local_llm", "builtin_api_active", "persona_lines",
                     "set_flow", "begin_flow", "trim_current_from_history", "AI_TOOLS",
                     "log_action", "cost_record", "clean_local_reply"):
            self.assertTrue(hasattr(chat_worker, name), name)

    def test_presence_worker_after_split(self):
        self.assertEqual(main.clean_presence_line.__module__, "presence_worker")
        self.assertEqual(main.PresenceReplyWorker.__module__, "presence_worker")
        self.assertEqual(main.LifeLineWorker.__module__, "presence_worker")
        self.assertEqual(main.clean_presence_line("**你好呀，今天怎么样**"),
                         "你好呀，今天怎么样")
        self.assertEqual(main.clean_presence_line("短"), "")

    def test_sticker_core_after_split(self):
        self.assertEqual(main.sticker_files.__module__, "sticker_core")
        self.assertEqual(main.sticker_mood.__module__, "sticker_core")
        self.assertEqual(main.pick_sticker.__module__, "sticker_core")
        self.assertEqual(main.sticker_mood("今天好开心"), "开心")
        self.assertEqual(main.sticker_mood("有点委屈"), "委屈")
        self.assertEqual(main.pick_sticker("好开心"), main.pick_sticker("好开心"))

    def test_llm_client_after_split(self):
        self.assertEqual(main.llm_once.__module__, "llm_client")
        self.assertEqual(main.local_llm_once.__module__, "llm_client")
        self.assertEqual(main.needs_cloud_text.__module__, "llm_client")
        self.assertEqual(main.needs_cloud_text("帮我打开浏览器"), "工具/桌面操作")
        self.assertEqual(main.needs_cloud_text("你是谁"), "")

    def test_prompt_text_after_split(self):
        self.assertEqual(main.prompt_lines.__module__, "prompt_text")
        self.assertEqual(main.cn_hour.__module__, "prompt_text")
        self.assertEqual(main.cn_hour(14), "下午2点")
        self.assertTrue(main.prompt_lines("greet"))
        lines = main.prompt_lines("greet")
        self.assertTrue(main.prompt_one("greet") in lines)

    def test_diary_core_after_split(self):
        self.assertEqual(main.diary_add.__module__, "diary_core")
        rec = main.diary_add("测试", "写入一句")
        self.assertTrue(rec)
        rows = main.diary_read_day(time.strftime("%Y-%m-%d"))
        self.assertTrue(any(r.get("text") == "写入一句" for r in rows))

    def test_about_fornow_link_opens_external(self):
        self.assertEqual(main.AboutDialog.__module__, "about_ui")
        with mock.patch.object(main.QtGui.QDesktopServices, "openUrl") as op:
            win = main.AboutDialog(None, "作者：fornow")
            win._on_body_link("http://fornow.cc")
            op.assert_called_once()
            self.assertIn("fornow.cc", op.call_args[0][0].toString())
            win.close()
            win.deleteLater()
        self.app.processEvents()

    def test_memory_core_after_split(self):
        self.assertEqual(main.memory_notes.__module__, "memory_core")
        self.assertEqual(main.memory_organize.__module__, "memory_core")
        self.assertIsInstance(main.memory_notes(), list)
        self.assertGreater(main.memory_similar("喜欢猫", "喜欢猫咪"), 0.3)
        out, stat = main.memory_organize(["名字：小王", "名字：小王"])
        self.assertEqual(stat["deduped"], 1)
        self.assertEqual(out, ["名字：小王"])

    def test_skin_utils_after_split(self):
        self.assertEqual(main.custom_skin_path.__module__, "skin_utils")
        self.assertTrue(main.custom_skin_path("idle").endswith("idle.png"))
        self.assertFalse(main.custom_skin_active())

    def test_screen_utils_after_split(self):
        self.assertEqual(main.geo_at.__module__, "screen_utils")
        self.assertEqual(main.map_relative_pos(100, 50, 200, 100,
                                               QRect(0, 0, 1000, 1000),
                                               QRect(0, 0, 2000, 1000)), (180, 45))
        self.assertGreater(main.fit_height_for_screen(QRect(0, 0, 1920, 1040)), 100)

    def test_link_ui_after_split(self):
        self.assertEqual(main.LinkDialog.__module__, "link_ui")
        self.assertEqual(main.LinkWorker.__module__, "link_ui")
        win = main.LinkDialog(self.pet)
        self.assertTrue(win.out.toPlainText())
        win.close()
        win.deleteLater()
        self.app.processEvents()

    def test_qq_core_after_split(self):
        self.assertEqual(main.tidy_qq_text.__module__, "qq_core")
        self.assertEqual(main.chat_app_windows.__module__, "qq_core")
        self.assertEqual(main.tidy_qq_text("  a\u200b  b \r\n\r\n\r\n c  "), "a b\n\nc")
        self.assertIsInstance(main.chat_app_windows(), list)
        self.assertTrue(main.qq_core.QZONE_SESSION_PATH.endswith("qzone_session.json"))

    def test_persona_core_after_split(self):
        self.assertEqual(main.persona_lines.__module__, "persona_core")
        self.assertEqual(main.clean_local_reply.__module__, "persona_core")
        main.mark_said("测试防复读句")
        self.assertIn("测试防复读句", main.said_recent(3))
        self.assertTrue(main.line_said("测试防复读句"))
        self.assertEqual(main.clean_local_reply("我是一个语言模型", "你是谁"),
                         "我是小羽呀，住在你桌面上的那个。")

    def test_voice_echo_bypasses_said_dedupe(self):
        self.assertEqual(main.SpeechBubble.__module__, "bubble_ui")
        self.assertEqual(main.PromptDialog.__module__, "bubble_ui")
        self.assertEqual(main.StickerPopup.__module__, "bubble_ui")
        self.assertEqual(main.AboutDialog.__module__, "about_ui")
        pet = _FakePet()
        pet.show()
        bubble = main.SpeechBubble(pet)
        try:
            with mock.patch.object(main.bubble_ui, "said_recent", return_value=["同一句"]):
                bubble.show_text("同一句", QPoint(10, 10), 900, speak=False,
                                 priority=1)
                self.assertFalse(bubble.isVisible())
                bubble.show_text("同一句", QPoint(10, 10), 900, speak=False,
                                 priority=1, force=True)
                self.assertTrue(bubble.isVisible())
        finally:
            bubble.hide()
            bubble.deleteLater()
            pet.hide()

    def test_voice_speaker_split_constructs(self):
        sp = main.Speaker({"tts_enabled": False})
        self.assertEqual(sp._synth_q.maxsize, 12)
        self.assertFalse(sp.say("不会播的测试句"))
        sp.shutdown()

    def test_macro_manager_dialog_lists_scripts(self):
        store = macros.MacroStore(os.path.join(_TMP, "macros_dialog"))
        store.save("演示脚本", [{"kind": "key", "vk": 65, "down": True}])
        pet = QWidget()
        pet.macros = store
        pet.tail_point = lambda: QPoint(0, 0)
        pet.open_macro_dir = lambda: None
        pet.run_macro = lambda name: None
        dlg = macro_ui.MacroManagerDialog(pet)
        try:
            self.assertEqual(dlg.list.count(), 1)
            self.assertEqual(dlg.list.item(0).text(), "演示脚本")
            self.assertTrue(dlg.btn_run.isEnabled())
        finally:
            dlg.close()
            dlg.deleteLater()
            pet.deleteLater()

    @classmethod
    def tearDownClass(cls):
        try:
            ui_kit._stop_outside_monitor()
        except Exception:
            pass
        cls.pet.close()
        cls.pet.deleteLater()
        cls.app.processEvents()


if __name__ == "__main__":
    unittest.main()
