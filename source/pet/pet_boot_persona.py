# -*- coding: utf-8 -*-
"""人格与大脑：台词库、提示词与 LLM 调用。"""
import llm_client
import persona_core
import prompt_text

import pet_persona_data


def build(ns):
    pet_persona_data.build(ns)
    (PERSONA_CATS, KEYWORDS, persona_lines, persona_style_samples,
     mark_said, said_recent, line_said, pick_unsaid,
     repeated_fragment, local_reply,
     clean_local_reply) = persona_core.build(ns)
    ns.update({
        "PERSONA_CATS": PERSONA_CATS, "KEYWORDS": KEYWORDS,
        "persona_lines": persona_lines,
        "persona_style_samples": persona_style_samples,
        "mark_said": mark_said, "said_recent": said_recent,
        "line_said": line_said, "pick_unsaid": pick_unsaid,
        "repeated_fragment": repeated_fragment,
        "local_reply": local_reply,
        "clean_local_reply": clean_local_reply,
    })
    (prompt_lines, startup_line, prompt_one, cn_hour) = prompt_text.build(ns)
    ns.update({"prompt_lines": prompt_lines, "startup_line": startup_line,
               "prompt_one": prompt_one, "cn_hour": cn_hour})
    (llm_once, local_llm_once, needs_cloud_text) = llm_client.build(ns)
    ns.update({"llm_once": llm_once, "local_llm_once": local_llm_once,
               "needs_cloud_text": needs_cloud_text,
               "resolve_model_id": llm_client.resolve_model_id})
