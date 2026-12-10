# -*- coding: utf-8 -*-
"""离线验证语音识别链路：把一段 wav（16k 单声道）喂给 Vosk，看能不能识别成中文。"""
import json
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "pet"))

import main as M  # noqa: E402
import vosk  # noqa: E402


def main():
    wav = sys.argv[1]
    import wave
    with wave.open(wav, "rb") as w:
        rate = w.getframerate()
        raw = w.readframes(w.getnframes())
    print("wav", rate, len(raw) // 2, "samples")
    model = M._load_vosk_model(vosk, os.path.join(M.MODEL_DIR, "vosk-model-small-cn-0.22"))
    print("model", bool(model))
    rec = vosk.KaldiRecognizer(model, rate)
    rec.SetWords(False)
    text = ""
    step = rate * 2
    for i in range(0, len(raw), step):
        if rec.AcceptWaveform(raw[i:i + step]):
            text += json.loads(rec.Result()).get("text", "")
    text += json.loads(rec.FinalResult()).get("text", "")
    print("RESULT:", text)


if __name__ == "__main__":
    main()
