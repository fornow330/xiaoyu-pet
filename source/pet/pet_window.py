# -*- coding: utf-8 -*-
"""PetWindow 的组合声明：只决定 28 个 mixin 的 MRO 顺序和信号。

方法实现仍在各自 mixin 模块里；把组合集中在这里，main.py 不再需要
维护一长串基类列表。
"""
from PyQt5.QtCore import pyqtSignal
from PyQt5.QtWidgets import QWidget

from pet_macro_mixin import PetMacroMixin
from pet_presence_mixin import PetPresenceMixin
from pet_life_mixin import PetLifeMixin
from pet_care_mixin import PetCareMixin
from pet_feature_mixin import PetFeatureMixin
from pet_ai_tools_mixin import PetAiToolsMixin
from pet_voice_mixin import PetVoiceMixin
from pet_reminder_mixin import PetReminderMixin
from pet_win_tools_mixin import PetWinToolsMixin
from pet_lifecycle_mixin import PetLifecycleMixin
from pet_screen_mixin import PetScreenMixin
from pet_draw_mixin import PetDrawMixin
from pet_behavior_mixin import PetBehaviorMixin
from pet_motion_mixin import PetMotionMixin
from pet_drag_mixin import PetDragMixin
from pet_focus_mixin import PetFocusMixin
from pet_edge_mixin import PetEdgeMixin
from pet_init_mixin import PetInitMixin
from pet_chat_state_mixin import PetChatStateMixin
from pet_health_mixin import PetHealthMixin
from pet_domain_mixin import PetDomainMixin
from pet_shell_mixin import PetShellMixin
from pet_settings_mixin import PetSettingsMixin
from pet_mask_mixin import PetMaskMixin
from pet_paint_mixin import PetPaintMixin
from pet_capture_mixin import PetCaptureMixin
from pet_affinity_mixin import PetAffinityMixin
from pet_entry_mixin import PetEntryMixin
from pet_privacy_mixin import PetPrivacyMixin
from pet_peek_mixin import PetPeekMixin
from pet_mcp_mixin import PetMcpMixin
from pet_doubao_mixin import PetDoubaoMixin
from pet_live_mixin import PetLiveMixin
from pet_power_mixin import PetPowerMixin


class PetWindow(PetMacroMixin, PetPresenceMixin, PetLifeMixin, PetCareMixin,
                PetFeatureMixin, PetAiToolsMixin, PetVoiceMixin,
                PetReminderMixin, PetWinToolsMixin, PetLifecycleMixin,
                PetScreenMixin, PetDrawMixin, PetBehaviorMixin,
                PetMotionMixin, PetDragMixin, PetFocusMixin,
                PetEdgeMixin,
                PetInitMixin, PetChatStateMixin, PetHealthMixin,
                PetDomainMixin, PetShellMixin, PetSettingsMixin,
                PetMaskMixin, PetPaintMixin, PetCaptureMixin,
                PetAffinityMixin, PetEntryMixin, PetPrivacyMixin,
                PetPeekMixin, PetMcpMixin, PetDoubaoMixin, PetLiveMixin,
                PetPowerMixin, QWidget):
    wake_preloaded = pyqtSignal(bool)
