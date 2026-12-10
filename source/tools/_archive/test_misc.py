# -*- coding: utf-8 -*-
"""验收：语音合成缓存、开机自启注册表、提醒触发。"""
import os
import sys

from PyQt5 import QtWidgets
from PyQt5.QtCore import QTimer

HERE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pet")
sys.path.insert(0, HERE)
import main as M  # noqa: E402

app = QtWidgets.QApplication(sys.argv[:1])
pet = M.PetWindow()


def say():
    pet.speaker.say("主人，喝口水吧~")
    print("say issued", flush=True)


def check_tts():
    d = os.path.join(M.DATA_DIR, "tts")
    files = os.listdir(d) if os.path.isdir(d) else []
    for f in files:
        p = os.path.join(d, f)
        print("tts file", f, os.path.getsize(p), flush=True)
    print("tts count", len(files), flush=True)


def autostart():
    print("autostart before", pet.autostart_on(), flush=True)
    pet.toggle_autostart()
    print("autostart after on", pet.autostart_on(), flush=True)
    pet.toggle_autostart()
    print("autostart after off", pet.autostart_on(), flush=True)


def remind():
    pet.next_water = 0
    pet.on_reminder()
    print("reminder fired, face", pet.face, flush=True)


def finish():
    app.quit()


QTimer.singleShot(400, say)
QTimer.singleShot(3000, check_tts)
QTimer.singleShot(3400, autostart)
QTimer.singleShot(3800, remind)
QTimer.singleShot(5200, finish)
sys.exit(app.exec_())
