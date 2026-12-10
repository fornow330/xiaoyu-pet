"""下载并解压 Vosk 中文小模型到 pet\\models（语音陪聊离线识别用）。"""
import os
import sys
import urllib.request
import zipfile

URL = "https://alphacephei.com/vosk/models/vosk-model-small-cn-0.22.zip"
PET = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pet")
MODELS = os.path.join(PET, "models")
TARGET = os.path.join(MODELS, "vosk-model-small-cn-0.22")


def main():
    os.makedirs(MODELS, exist_ok=True)
    if os.path.isdir(TARGET) and os.path.exists(os.path.join(TARGET, "am", "final.mdl")):
        print("already ok:", TARGET)
        return 0
    zp = os.path.join(MODELS, "_vosk-cn.zip")
    if not os.path.exists(zp) or os.path.getsize(zp) < 40 * 1024 * 1024:
        print("downloading", URL)
        urllib.request.urlretrieve(URL, zp)
    print("zip size", os.path.getsize(zp))
    with zipfile.ZipFile(zp) as z:
        z.extractall(MODELS)
    print("extracted ->", TARGET, os.path.isdir(TARGET))
    if os.path.isdir(TARGET):
        for root, dirs, files in os.walk(TARGET):
            print(root, len(files))
            break
    return 0


if __name__ == "__main__":
    sys.exit(main())
