# -*- coding: utf-8 -*-
"""启动入口：DPI、QApplication、单实例锁、自检与事件循环。

依赖通过 build(globals()) 从 main.py 注入；main.py 末尾再调用 build，
之后 if __name__ == "__main__" 里执行本模块的 main()。
"""


def _seed(ns):
    for _k, _v in (ns or {}).items():
        if _k != "__builtins__":
            globals()[_k] = _v


def build(ns):
    ns = ns if isinstance(ns, dict) else {}
    _seed(ns)
    ns["main"] = main


def main():
    STARTUP.mark("main_enter")
    _install_crash_hook()
    if _CFG_SCHEMA_ISSUES:
        log_action("配置", "校验 · 类型/范围异常",
                   "共 %d 项：%s" % (len(_CFG_SCHEMA_ISSUES),
                                    "; ".join(_CFG_SCHEMA_ISSUES[:6])), "warn")
    # 让 Windows 按真实像素布局：高缩放（125%/150%）下窗口不会跑出屏幕。
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            softlog.log_exception('pet_launcher.main@13081', gap=60)
            pass
    QtWidgets.QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QtWidgets.QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("XiaoyuPet")
    # 统一直绘滚动条：所有窗口、列表、文本框和日志区都吃这套样式。
    app.setStyleSheet(SCROLLBAR_QSS)
    STARTUP.mark("qapp_ready")

    lock = QtCore.QLockFile(os.path.join(DATA_DIR, "pet.lock"))
    lock.setStaleLockTime(30000)
    if not lock.tryLock(100):
        QMessageBox.information(None, PET_NAME, "小羽已经在桌面上了，找找右下角～")
        return 0
    STARTUP.mark("single_instance_lock")

    icon = app_icon()
    app.setWindowIcon(icon)
    STARTUP.mark("app_icon")
    pet = PetWindow()
    STARTUP.mark("pet_window_created")

    if os.environ.get("PET_SELFTEST"):
        # 自检：截图 + 打印窗口/遮罩状态，方便无人值守验证
        def _grab():
            shot = pet.grab()
            out = os.path.join(os.path.dirname(APP_DIR), "_ref_frames", "grab.png")
            shot.save(out)
            print("geometry", pet.geometry().getRect())
            print("scale_h", pet.scale_h, "face", pet.face)
            print("mask rects", len(pet.mask().rects()) if not pet.mask().isEmpty() else 0)
            print("mask bounds", pet.mask().boundingRect().getRect())
            print("window", pet.geometry().getRect(), "opacity", pet.windowOpacity(),
                  "dpr", pet.devicePixelRatioF())
            print("alpha mask ok", getattr(pet, "_mask_ok", None))
            print("grab saved", out, shot.size())
            app.quit()

        QTimer.singleShot(2600, _grab)
        return app.exec_()

    pet.speaker.say(startup_line())
    return app.exec_()
