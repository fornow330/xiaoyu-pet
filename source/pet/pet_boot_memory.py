# -*- coding: utf-8 -*-
"""运行时数据：日记、QQ 与记忆库。"""
import diary_core
import memory_core
import qq_core


def build(ns):
    (diary_add, diary_read_day, diary_recent, diary_days,
     diary_prompt_text, diary_log_lines,
     diary_day_material) = diary_core.build(ns)
    (chat_app_windows, find_qq_exe, qq_find_window, qq_restore_from_taskbar,
     qq_show_window, qq_paste, qq_open_chat, qq_send_message,
     qzone_session_load, qzone_publish_text, tidy_qq_text) = qq_core.build(ns)
    (memory_bucket, memory_notes, memory_conflicts, memory_summary_text,
     memory_answer, memory_learn, mem_split, mem_bigrams, memory_similar,
     memory_search, memory_relevant, memory_backup, memory_organize,
     MEMORY_CATS) = memory_core.build(ns)
    ns.update({
        "diary_add": diary_add, "diary_read_day": diary_read_day,
        "diary_recent": diary_recent, "diary_days": diary_days,
        "diary_prompt_text": diary_prompt_text,
        "diary_log_lines": diary_log_lines,
        "diary_day_material": diary_day_material,
        "chat_app_windows": chat_app_windows, "find_qq_exe": find_qq_exe,
        "qq_find_window": qq_find_window,
        "qq_restore_from_taskbar": qq_restore_from_taskbar,
        "qq_show_window": qq_show_window, "qq_paste": qq_paste,
        "qq_open_chat": qq_open_chat, "qq_send_message": qq_send_message,
        "qzone_session_load": qzone_session_load,
        "qzone_publish_text": qzone_publish_text,
        "tidy_qq_text": tidy_qq_text,
        "memory_bucket": memory_bucket, "memory_notes": memory_notes,
        "memory_conflicts": memory_conflicts,
        "memory_summary_text": memory_summary_text,
        "memory_answer": memory_answer, "memory_learn": memory_learn,
        "_mem_split": mem_split, "_mem_bigrams": mem_bigrams,
        "memory_similar": memory_similar, "memory_search": memory_search,
        "memory_relevant": memory_relevant, "memory_backup": memory_backup,
        "memory_organize": memory_organize, "MEMORY_CATS": MEMORY_CATS,
    })
