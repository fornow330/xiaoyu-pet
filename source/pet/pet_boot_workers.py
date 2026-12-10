# -*- coding: utf-8 -*-
"""工作线程：私教、陪伴、聊天、后台任务、语音识别与界面样式。"""
import background_workers
import chat_worker
import ear_worker
import presence_worker
import tutor_workers

import pet_chat_history
import pet_ui_styles
import pet_vosk_model


def build(ns):
    (TutorPlanWorker, TutorAskWorker, TutorNoteWorker) = tutor_workers.build(ns)
    ns.update({"TutorPlanWorker": TutorPlanWorker,
               "TutorAskWorker": TutorAskWorker,
               "TutorNoteWorker": TutorNoteWorker})
    (clean_presence_line, PresenceReplyWorker,
     LifeLineWorker) = presence_worker.build(ns)
    ns.update({"clean_presence_line": clean_presence_line,
               "PresenceReplyWorker": PresenceReplyWorker,
               "LifeLineWorker": LifeLineWorker})

    pet_chat_history.build(ns)
    ns["ChatWorker"] = chat_worker.build(ns)
    (LocalModelPrepWorker, DelegateWorker) = background_workers.build(ns)
    ns.update({"LocalModelPrepWorker": LocalModelPrepWorker,
               "DelegateWorker": DelegateWorker})

    pet_vosk_model.build(ns)
    ns["EarWorker"] = ear_worker.build(ns)
    pet_ui_styles.build(ns)
