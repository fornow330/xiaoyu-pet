# -*- coding: utf-8 -*-
"""验收：设置面板、托盘、眨眼、过渡融合。"""
import os
import sys

from PyQt5 import QtWidgets
from PyQt5.QtCore import QTimer

HERE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pet")
sys.path.insert(0, HERE)
import main as M  # noqa: E402

OUT = os.path.join(os.path.dirname(HERE), "_ref_frames")

app = QtWidgets.QApplication(sys.argv[:1])
pet = M.PetWindow()
pet.apply_scale(300, remember=False)
pet.move(900, 500)


def grab(w, name):
    pm = w.grab()
    pm.save(os.path.join(OUT, name))
    return pm.size()


def step_blink():
    print("before blink face", pet.face, flush=True)
    pet.do_blink()
    print("during blink face", pet.face, flush=True)


def step_blink_back():
    print("after blink face", pet.face, flush=True)


def step_fade():
    pet.cur = "pose_shift"
    pet.set_face("pose_shift", fade=0.4)


def step_fade_mid():
    print("fade mid: face", pet.face, "trans_t", round(pet.trans_t, 2), "from", pet.trans_face_from, flush=True)
    grab(pet, "state_fade_mid.png")


def step_settings():
    sw = M.SettingsDialog(pet)
    sw.show()
    print("settings shown", sw.isVisible(), flush=True)
    QTimer.singleShot(600, lambda: (print("set size", grab(sw, "state_settings.png"), flush=True), sw.close()))


def step_tray():
    print("tray visible", pet.tray.isVisible(), "menu actions", len(pet.menu.actions()), flush=True)
    print("autostart label", [a.text() for a in pet.menu.actions() if "自启" in a.text()], flush=True)


def finish():
    app.quit()


QTimer.singleShot(600, step_blink)
QTimer.singleShot(1000, step_blink_back)
QTimer.singleShot(1400, step_fade)
QTimer.singleShot(1700, step_fade_mid)
QTimer.singleShot(2800, step_settings)
QTimer.singleShot(3600, step_tray)
QTimer.singleShot(4200, finish)

sys.exit(app.exec_())
