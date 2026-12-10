# -*- coding: utf-8 -*-
"""PetWindow 的引导、健康日志、场景与表情方法组（mixin）。

从 main.py 拆出；诊断窗口、场景与表情资源依赖由 build(globals()) 注入。"""
from __future__ import annotations


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


class PetHealthMixin:
    def trim_visual_caches(self, reason=""):
        """空闲/隐藏时丢掉可重建的合成图缓存；基础立绘和点击轮廓不动。"""
        caches = [getattr(self, "_person_cache", None),
                  getattr(self, "_tint_cache", None),
                  getattr(self, "_domain_glow_cache", None),
                  getattr(self, "_drawn_box_cache", None)]
        n = sum(len(c) for c in caches if c is not None)
        if n:
            for c in caches:
                if c is not None:
                    c.clear()
            try:
                self.sprites.sway_cache.clear()
                self.sprites.peek_cache.clear()
                self.sprites.head_cache.clear()
            except Exception:
                softlog.log_exception('main.PetWindow.trim_visual_caches', gap=60)
            log_action("内存", "回收 · 图像缓存",
                       "%s · %d 项" % (reason or "空闲", n), "ok")
        self._last_pix_trim = time.time()
        return n

    def run_scene(self, scene):
        if self.scene_run_win is not None:
            try:
                self.scene_run_win.close()
                self.scene_run_win.deleteLater()
            except RuntimeError:
                softlog.log_exception('main.PetWindow.run_scene@8610', gap=60)
                pass
        begin_flow("scene", 120)
        log_action("场景卡片", "触发 · 开始跑场景",
                   "场景=“%s” · %d 个步骤" % (scene.get("title", ""),
                                              len(scene.get("steps") or [])), "ok")
        diary_add("场景", scene.get("title", ""))
        self.scene_run_win = SceneRunnerDialog(self, scene)
        self.scene_run_win.show()
        self.scene_run_win.raise_()
        self.scene_run_win.activateWindow()


    def maybe_show_guide(self):
        if CFG.get("guide_seen", False):
            return
        self.show_guide()

    def show_guide(self):
        self.guide_win = GuideDialog(self)
        self.guide_win.finished.connect(self._guide_closed)
        self.guide_win.show()
        self.guide_win.raise_()
        self.guide_win.activateWindow()

    def _guide_closed(self, _r=0):
        CFG["guide_seen"] = True
        save_cfg(CFG)
        self.guide_win = None

    def recent_errors(self, n=10):
        """最近失败记录：统一错误诊断面板的数据源。"""
        rows = []
        for path in (ACTION_LOG_PATH, DEBUG_LOG_PATH):
            try:
                for rec in _tail_records(path, 400 * 1024):
                    if str(rec.get("status") or "") in ("failed", "error", "异常"):
                        rows.append(rec)
            except Exception:
                continue
        rows.sort(key=lambda r: str(r.get("time") or ""), reverse=True)
        return rows[:max(1, int(n))]

    def open_health_log(self, tab="log"):
        """操作日志 / 一键自检 / 错误诊断：只开一个窗口，用页签切换。"""
        win = getattr(self, "health_win", None)
        if win is not None:
            try:
                idx = {"log": 0, "check": 1, "diag": 2}.get(str(tab or "log"), 0)
                win.tabs.setCurrentIndex(idx)
                if tab == "check" and not win._check_loaded:
                    win.refresh_check()
                elif tab == "diag":
                    win.diag_page.reload()
                elif tab == "log":
                    win.log_page.reload()
                win.show()
                win.raise_()
                win.activateWindow()
                return
            except RuntimeError:
                self.health_win = None
        self.health_win = HealthLogDialog(self, tab)
        self.health_win.finished.connect(lambda _r=0: setattr(self, "health_win", None))
        self.health_win.show()
        self.health_win.raise_()
        self.health_win.activateWindow()

    def selfcheck_rows(self):
        """一键自检：本地模型/云端 Key/热键/OCR/磁盘/内存/备份/计划/聊天/日志，直接说人话。"""
        rows = []
        try:
            ok = local_llm.can_run_local()
            rows.append(("本地模型", "正常 · MNN-Pocket-0.3B 可运行" if ok
                         else "异常 · 模型或运行库缺失"))
        except Exception as e:
            rows.append(("本地模型", "异常 · " + type(e).__name__))
        if self.cloud_available():
            rows.append(("云端 Key", "正常 · 自定义 Key（只存本机）"))
        else:
            rows.append(("云端 Key", "未配置 · 长文/推理会走本地小模型"))
        hk_map = self.hotkey_map()
        configured = [a for a, _n, _d in HOTKEY_ACTIONS if hk_map.get(a)]
        if not configured:
            rows.append(("全局热键", "未设置 · 不常驻监听"))
        else:
            self.start_hotkey()          # 点自检时现场检查一次
            bad = [a for a, ok in (self.hotkey_ok or {}).items() if not ok]
            names = {a: n for a, n, _d in HOTKEY_ACTIONS}
            if bad:
                rows.append(("全局热键", "异常 · 被占用或不可用："
                             + "、".join(names.get(a, a) for a in bad)))
            else:
                rows.append(("全局热键", "正常 · 可用（只在启动 / 修改 / 自检时检查，不常驻监听）"))
        try:
            import importlib.util
            rows.append(("OCR", "正常 · RapidOCR 已安装，独立子进程运行"
                         if importlib.util.find_spec("rapidocr_onnxruntime") else "异常 · 未安装"))
        except Exception:
            rows.append(("OCR", "异常 · 检查失败"))
        try:
            rows.append(("OCR 子进程", ("正常 · 常驻 worker 运行中" if ocr_bridge.worker_alive()
                                       else "正常 · 桥接就绪，首次识别时启动 worker")
                         if (ocr_bridge.available() and os.path.exists(ocr_bridge._MAIN))
                         else "异常 · 桥接脚本或 main.py 缺失"))
        except Exception:
            rows.append(("OCR 子进程", "异常 · 检查失败"))
        try:
            du = shutil.disk_usage(DATA_DIR)
            free_gb = du.free / (1024.0 ** 3)
            rows.append(("磁盘", "正常 · 配置盘剩 %.1f GB" % free_gb if free_gb >= 1.0
                         else "偏低 · 配置盘只剩 %.1f GB，先清点垃圾" % free_gb))
        except Exception:
            rows.append(("磁盘", "异常 · 读不到剩余空间"))
        try:
            import psutil
            mem = float(psutil.virtual_memory().percent)
            rows.append(("内存守护", "正常 · 当前 %.0f%%，开关=%s" % (
                mem, "开" if CFG.get("mem_guard", True) else "关")))
        except Exception:
            rows.append(("内存守护", "异常 · 读不到内存"))
        backups = [n for n in ("config.json.bak1", "config.json.bak2", "config.json.bak3")
                   if os.path.exists(os.path.join(DATA_DIR, n))]
        rows.append(("配置备份", "正常 · 有 %d 份轮转备份" % len(backups)
                     if backups else "提示 · 还没有配置备份，第一次保存后才生成"))
        rows.append(("计划备份", "正常 · 上一版可恢复" if tutor_has_prev()
                     else "提示 · 还没有上一版计划（换计划后自动留档）"))
        wins = chat_app_windows()
        rows.append(("聊天助手", ("正常 · 检测到 %d 个 QQ/微信窗口" % len(wins)) if wins
                     else "提示 · 先把 QQ/微信聊天窗口打开（不检查是否安装）"))
        rows.append(("日志", "正常 · " + ("调试日志已开" if CFG.get("debug_log")
                     else "主日志 + 调试日志分离")))
        text = "\n".join("%s：%s" % (k, v) for k, v in rows)
        log_action("自检", "完成", text.replace("\n", "；")[:400], "ok")
        return rows



    def send_sticker_manual(self):
        if self.show_sticker(""):
            return
        self.bubble.show_text("表情包文件夹还是空的，右键「陪伴互动 → 表情包管理」先放几张图",
                              self.tail_point(), 5000)

    def show_sticker(self, text="", path=""):
        """弹一张表情包：聊天只有带情绪才弹，手动点则随机一张。"""
        if not CFG.get("sticker_on", True) or self.domain_on:
            return False
        if not path:
            if text and not sticker_mood(str(text)):
                return False
            path = pick_sticker(str(text or ""))
        if not path:
            return False
        try:
            if self.sticker_pop is None:
                self.sticker_pop = StickerPopup(self)
            ok = self.sticker_pop.show_sticker(path, self.tail_point())
        except Exception as e:
            log_action("表情包", "显示失败", type(e).__name__ + ": " + str(e)[:100], "failed")
            return False
        log_action("表情包", "显示 · 表情包", "文件=%s · 触发=%s" % (
            os.path.basename(path), (str(text) or "手动")[:60]), "ok")
        return bool(ok)


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return PetHealthMixin
