# -*- coding: utf-8 -*-
"""PetWindow 的隐私遮挡方法组（mixin）。

前台出现密码框 / UAC 凭据框 / 锁屏时：
- 用双手捂住双眼的立绘（hands_eyes 帧），闭着眼不偷看，比单纯眨眼更可爱；
- 收起正在显示的气泡，期间不再主动搭话；
- 截屏链路全部停手（presence 不截图、AI 工具的 screenshot 直接拒绝）。
判定逻辑全在 privacy_guard，这里只管"看见什么就怎么表现"。
"""
from __future__ import annotations

import time

from PyQt5.QtWidgets import QMessageBox

import privacy_guard

_CONSENT_TEXTS = {
    "ocr": (
        "开启前台感知（读屏 OCR）",
        "开启后每 2 分钟读取一次当前前台窗口的文字，只在内存里 OCR、不保存截图；"
        "遇到密码、登录、支付、验证码等窗口会自动跳过。\n\n"
        "识别到的文字在本地话术失败时，可能发给你配置的云端模型换一句说法。"
        "这可能包含你或聊天对方的个人信息。\n\n"
        "只在你明确同意后开启；可随时在设置里关闭。",
    ),
    "clip": (
        "开启剪贴板历史",
        "开启后会把你复制过的文字保存在本机历史，方便搜索和再次复制。\n\n"
        "复制过的密码、验证码、Token、私钥也可能被原样记录。"
        "历史只存本机、不上传，但同机其他程序或备份可能读到。\n\n"
        "建议不用时保持关闭；开启后可在剪贴板窗口一键清空。",
    ),
    "wake": (
        "开启语音唤醒（常驻麦克风）",
        "开启后麦克风会常驻监听唤醒词「小羽」，识别在本机 Vosk 完成，"
        "原始音频不上传、不保存。\n\n"
        "但常驻开麦会采集环境声音，同住人、同事的声音也可能被录进识别缓冲。"
        "只在你明确同意后开启；可随时在设置或右键菜单关闭。",
    ),
}


def _seed(ns):
    g = globals()
    for k, v in (ns or {}).items():
        if k.startswith("__"):
            continue
        g[k] = v


class PetPrivacyMixin:
    def ask_privacy_consent(self, feature):
        """第一次开启读屏/剪贴板/常驻麦克风前，单独弹窗确认。

        返回 True 表示已同意或之前同意过；False 表示用户取消。
        """
        key = "consent_" + str(feature)
        try:
            if bool(CFG.get(key)):
                return True
        except Exception:
            softlog.log_exception('privacy.consent_read', gap=60)
        title, body = _CONSENT_TEXTS.get(str(feature), ("隐私确认", "是否开启该功能？"))
        box = QMessageBox(self)
        box.setWindowTitle("小羽 · " + title)
        box.setIcon(QMessageBox.Warning)
        box.setText(body)
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        box.setDefaultButton(QMessageBox.No)
        try:
            box.button(QMessageBox.Yes).setText("我已了解并同意")
            box.button(QMessageBox.No).setText("取消")
        except Exception:
            softlog.log_exception('privacy.consent_button_text', gap=60)
        if box.exec_() != QMessageBox.Yes:
            return False
        CFG[key] = True
        saver = globals().get("save_cfg")
        if not callable(saver):
            try:
                from pet_config_store import save_cfg as saver
            except Exception:
                saver = None
        if callable(saver):
            try:
                saver(CFG)
            except Exception:
                softlog.log_exception('privacy.consent_save', gap=60)
        return True

    def privacy_guard_on(self):
        """总开关：设置里的 privacy_on，默认开。"""
        try:
            return bool(CFG.get("privacy_on", True))
        except Exception:
            return True

    def on_privacy_tick(self, now):
        """跟着主循环每 0.6 秒看一眼，不额外开定时器。"""
        if not self.isVisible() or getattr(self, "_quitting", False):
            return
        if not self.privacy_guard_on():
            if getattr(self, "_secret_mode", False):
                self._set_secret_mode(False)
            return
        try:
            secret, reason = privacy_guard.check()
        except Exception:
            softlog.log_exception('privacy.on_privacy_tick', gap=60)
            return
        if bool(secret) != bool(getattr(self, "_secret_mode", False)):
            self._set_secret_mode(bool(secret), reason)

    def _set_secret_mode(self, on, reason=""):
        on = bool(on)
        if bool(getattr(self, "_secret_mode", False)) == on:
            return
        self._secret_mode = on
        if on:
            self._secret_at = time.time()
            # 记住进遮挡前的表情，退出时原样还回去（睡觉、招手这些状态不能被吃掉）
            self._secret_prev_face = getattr(self, "face", "idle")
            try:
                # 把正在进行的踮脚/换脚、场景动作收起来，免得下一秒把捂眼的帧顶掉
                self.cur = "idle"
                self.flip = False
                self._life_scene = None
                self._life_face = None
            except Exception:
                softlog.log_exception('privacy.reset_pose@secret', gap=60)
            try:
                # 贴边羽毛/领域展开时画的不是人物帧，别硬换表情；
                # 睡着时保持睡姿，别把她摇成站着的捂眼
                if (self.face not in ("blink_closed", "hands_eyes")
                        and not getattr(self, "sleeping", False)
                        and self.face != "sleep"
                        and getattr(self, "edge_mode", None) is None
                        and not getattr(self, "domain_on", False)):
                    self.set_face("hands_eyes", fade=0.05)
            except Exception:
                softlog.log_exception('privacy.set_face@secret', gap=60)
            try:
                if self.bubble is not None and self.bubble.isVisible():
                    self.bubble.hide()
            except Exception:
                softlog.log_exception('privacy.hide_bubble@secret', gap=60)
            log_action("隐私", "捂眼 · 停手",
                       "前台=%s · 截图与主动搭话已暂停" % (reason or "密码场景"),
                       "quiet")
            return
        prev = getattr(self, "_secret_prev_face", "idle")
        try:
            if (self.face in ("blink_closed", "hands_eyes")
                    and prev in self.sprites.frames):
                self.set_face(prev, fade=0.18)
                # 先把还回去的表情托住 3 秒，别一退出来就被眼神跟随改成 idle
                self._face_hold_until = time.time() + 3.0
        except Exception:
            softlog.log_exception('privacy.set_face@restore', gap=60)
        log_action("隐私", "恢复", "密码场景结束 · 继续陪着", "quiet")

    def privacy_blocks_capture(self):
        """给截屏类入口用：现在能不能抓屏幕。"""
        return bool(getattr(self, "_secret_mode", False))

    def privacy_blocks_chatter(self):
        """主动搭话用：密码场景里不要开口。"""
        return bool(getattr(self, "_secret_mode", False))

    def toggle_privacy_guard(self):
        CFG["privacy_on"] = not bool(CFG.get("privacy_on", True))
        save_cfg(CFG)
        if not CFG["privacy_on"]:
            self._set_secret_mode(False)
        self.build_menu()
        self.bubble.show_text("密码遮挡：%s" % ("开" if CFG["privacy_on"] else "关"),
                              self.tail_point(), 2600)


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    return PetPrivacyMixin