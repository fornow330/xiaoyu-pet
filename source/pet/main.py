# -*- coding: utf-8 -*-
"""小羽 · 桌面桌宠（PyQt5）

入口只负责两件事：OCR 子进程最早分流、把启动装配交给 pet_app。
窗口、托盘、聊天、提醒等实现分别在 mixin 与独立模块中。

⚠️ 坐标约定（后续改动必须遵守，别再踩坑）：
1. 所有窗口定位一律用 Qt 逻辑坐标：QWidget.x()/y()、move()、QCursor.pos()、
   QScreen.geometry()/availableGeometry() 是同一套坐标，直接混用。
2. 不要用 GetSystemMetrics / GetDpiForSystem / GetWindowRect / devicePixelRatio
   把 Qt 逻辑坐标换算成物理像素再 move()。125% 缩放下逻辑桌面是 1920×1140、
   物理像素是 1536×912，换算后会从右下角被拽到屏幕中间偏左上。
3. Win32 / PIL / pyautogui 这些系统边界才用物理像素；它们只负责截图、OCR、
   模拟键鼠，不能把结果直接当 Qt 坐标使用，反之亦然。
"""
import sys

# OCR 子进程必须最先分流：此时还没加载 Qt、local_llm、配置等重依赖，
# 避免 onnxruntime 和这些库同进程抢 DLL 导致 0xC0000005。
import pet_ocr_worker
pet_ocr_worker.run_if_requested()

import pet_app
pet_app.build(globals())

if __name__ == "__main__":
    sys.exit(main())
