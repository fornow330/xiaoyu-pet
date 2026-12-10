# -*- coding: utf-8 -*-
"""基础对话框：简单窗、聊天、设置、私教与体检日志。"""
import chat_ui
import extras
import health_ui
import settings_ui
import simple_dialogs
import tutor_ui


def build(ns):
    (CostDialog, StickerDialog, DiaryDialog) = simple_dialogs.build(ns)
    extras.softlog = ns["softlog"]
    extras.log_action = ns["log_action"]
    ChatWindow = chat_ui.build(ns)
    SettingsDialog = settings_ui.build(ns)
    TutorDialog = tutor_ui.build(ns)
    (ActionLogPage, SelfCheckPage, DiagnosticsPage,
     HealthLogDialog) = health_ui.build(ns)
    ns.update({
        "CostDialog": CostDialog, "StickerDialog": StickerDialog,
        "DiaryDialog": DiaryDialog, "ChatWindow": ChatWindow,
        "SettingsDialog": SettingsDialog, "TutorDialog": TutorDialog,
        "ActionLogPage": ActionLogPage, "SelfCheckPage": SelfCheckPage,
        "DiagnosticsPage": DiagnosticsPage,
        "HealthLogDialog": HealthLogDialog,
    })
