# -*- coding: utf-8 -*-
"""裁剪已构建的 onedir 产物。

默认只删构建后确认不影响桌宠的安全项：
- Qt5Qml / Qt5Quick / Qt5QmlModels：只用 QtWidgets，不加载 QML。
- opencv_videoio_ffmpeg500_64.dll：OCR 只做图片识别，不做视频解码。
- opengl32sw.dll 属于软件 OpenGL 兜底，默认保留；--aggressive 才移走。

移动而不是删除：所有文件都搬到 build/trim_backup/<时间戳>/ 下，可随时回滚。
"""
import argparse
import datetime as dt
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DIST = ROOT / "dist" / "小羽桌宠"
SAFE_FILES = [
    Path("_internal/PyQt5/Qt5/bin/Qt5Qml.dll"),
    Path("_internal/PyQt5/Qt5/bin/Qt5Quick.dll"),
    Path("_internal/PyQt5/Qt5/bin/Qt5QmlModels.dll"),
    Path("_internal/cv2/opencv_videoio_ffmpeg500_64.dll"),
]
AGGRESSIVE_FILES = [
    Path("_internal/PyQt5/Qt5/bin/opengl32sw.dll"),
    Path("_internal/PyQt5/Qt5/bin/libGLESv2.dll"),
]


def human(n):
    return "%.1f MB" % (n / 1024.0 / 1024.0)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dist", default=str(DEFAULT_DIST))
    parser.add_argument("--apply", action="store_true", help="真正移动文件；默认只预览")
    parser.add_argument("--aggressive", action="store_true",
                        help="额外移除 opengl32sw/libGLESv2；无硬件 OpenGL 的机器可能无法透明渲染")
    args = parser.parse_args()
    dist = Path(args.dist)
    if not dist.is_dir():
        print("dist 不存在：%s" % dist)
        return 2

    wanted = SAFE_FILES + (AGGRESSIVE_FILES if args.aggressive else [])
    existing, missing, total = [], [], 0
    for rel in wanted:
        path = dist / rel
        if path.is_file():
            existing.append((rel, path, path.stat().st_size))
            total += path.stat().st_size
        else:
            missing.append(rel)

    print("目标：%s" % dist)
    for rel, path, size in existing:
        print("  可移走 %-58s %10s" % (rel.as_posix(), human(size)))
    for rel in missing:
        print("  已不存在 %s" % rel.as_posix())
    print("合计可释放：%s" % human(total))

    if not args.apply:
        print("预览模式；加 --apply 才会移动文件。")
        return 0
    if not existing:
        print("没有需要处理的文件。")
        return 0

    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = ROOT / "build" / "trim_backup" / stamp
    backup.mkdir(parents=True, exist_ok=True)
    for rel, path, _size in existing:
        target = backup / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(path), str(target))
        print("已移走：%s" % rel.as_posix())
    print("备份目录：%s" % backup)
    return 0


if __name__ == "__main__":
    sys.exit(main())
