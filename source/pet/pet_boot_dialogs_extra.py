# -*- coding: utf-8 -*-
"""扩展对话框与系统工具：菜单、记忆、场景、工坊、气泡与链接。"""
import about_ui
import bubble_ui
import chat_assistant_ui
import chat_assist_worker
import link_ui
import memory_ui
import menu_ui
import quick_panel
import scene_ui
import system_tools
import task_ui
import workshop_ui


def build(ns):
    pw = ns["PetWindow"]
    (pw.build_menu, pw.build_tray) = menu_ui.build(ns)
    (pw.clean_memory, pw.on_local_tick, pw.top_memory,
     pw.on_mem_tick, pw.announce_system_status,
     pw._tool_get_system_status) = system_tools.build(ns)
    (NotesDialog, MemoryDialog) = memory_ui.build(ns)
    QuickPanelDialog = quick_panel.build(ns)
    (SceneDialog, SceneRunnerDialog) = scene_ui.build(ns)
    (GuideDialog, TaskCenterDialog) = task_ui.build(ns)
    AssetWorkshopDialog = workshop_ui.build(ns)
    ChatAssistantDialog = chat_assistant_ui.build(ns)
    (PromptDialog, SpeechBubble, StickerPopup, force_topmost,
     chat_ocr, assist_llm_text) = bubble_ui.build(ns)
    (ChatAssistWorker, to_int, parse_json_obj,
     parse_replies) = chat_assist_worker.build(ns)
    AboutDialog = about_ui.build(ns)
    LinkWorker, LinkDialog = link_ui.build(ns)

    ns.update({
        "NotesDialog": NotesDialog, "MemoryDialog": MemoryDialog,
        "QuickPanelDialog": QuickPanelDialog,
        "SceneDialog": SceneDialog, "SceneRunnerDialog": SceneRunnerDialog,
        "GuideDialog": GuideDialog, "TaskCenterDialog": TaskCenterDialog,
        "AssetWorkshopDialog": AssetWorkshopDialog,
        "ChatAssistantDialog": ChatAssistantDialog,
        "PromptDialog": PromptDialog, "SpeechBubble": SpeechBubble,
        "StickerPopup": StickerPopup, "force_topmost": force_topmost,
        "AboutDialog": AboutDialog,
        "LinkWorker": LinkWorker, "LinkDialog": LinkDialog,
        "ChatAssistWorker": ChatAssistWorker,
        "_chat_ocr": chat_ocr, "_assist_llm_text": assist_llm_text,
        "_to_int": to_int, "_parse_json_obj": parse_json_obj,
        "_parse_replies": parse_replies,
    })
