# -*- coding: utf-8 -*-
"""启动前半段之二：场景、私教、费用、链接与表情包。"""
from ai_tool_defs import AI_TOOLS

import cost_core
import link_core
import sticker_core
import pet_diary_store
import pet_scene_cards
import pet_tutor_helpers
import pet_win_input


def build(ns):
    ns["AI_TOOLS"] = AI_TOOLS
    pet_scene_cards.build(ns)
    pet_win_input.build(ns)
    pet_diary_store.build(ns)
    pet_tutor_helpers.build(ns)

    # 费用与链接要赶在界面模块 build 之前进场。
    (cost_dummy, cost_read, cost_rates, cost_est, cost_record,
     cost_stats, cost_tok_text, cost_text, cost_budget_alert) = cost_core.build(ns)
    (find_link, share_hint, url_host, url_site, parse_link,
     link_text) = link_core.build(ns)
    (sticker_files, sticker_mood, pick_sticker) = sticker_core.build(ns)
    ns.update({
        "_cost_blank": cost_dummy, "_cost_read": cost_read,
        "cost_rates": cost_rates, "cost_est": cost_est,
        "cost_record": cost_record, "cost_stats": cost_stats,
        "_tok_text": cost_tok_text, "cost_text": cost_text,
        "cost_budget_alert": cost_budget_alert,
        "find_link": find_link, "share_hint": share_hint,
        "url_host": url_host, "url_site": url_site,
        "parse_link": parse_link, "link_text": link_text,
        "sticker_files": sticker_files, "sticker_mood": sticker_mood,
        "pick_sticker": pick_sticker,
    })
