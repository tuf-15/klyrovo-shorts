"""Narration per beat: python3 tts2.py <video_id> [...]  (English, Kokoro af_heart)"""
import json, os, sys, subprocess
import numpy as np
import soundfile as sf
from specs import VIDEOS

ROOT = os.path.dirname(os.path.abspath(__file__))
M = "/home/claude/tts_models"
VOICE, CODE, SPEED = "af_heart", "en-us", 1.12


def trim(x, sr, thr=0.01):
    idx = np.where(np.abs(x) > thr)[0]
    if len(idx):
        x = x[max(0, idx[0] - int(0.02 * sr)): idx[-1] + int(0.05 * sr)]
    return x


if __name__ == "__main__":
    from kokoro_onnx import Kokoro
    k = Kokoro(f"{M}/kokoro-v1.0.onnx", f"{M}/voices-v1.0.bin")
    for vid in sys.argv[1:]:
        out = f"{ROOT}/audio/{vid}"
        os.makedirs(out, exist_ok=True)
        durs = {}
        for i, b in enumerate(VIDEOS[vid]["beats"]):
            s, sr = k.create(b["say"], voice=VOICE, speed=SPEED, lang=CODE)
            s = trim(np.asarray(s), sr)
            tmp = f"{out}/b{i}_raw.wav"
            sf.write(tmp, s, sr)
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", tmp, "-ar", "48000", "-ac", "1",
                            f"{out}/b{i}.wav"], check=True)
            os.remove(tmp)
            durs[f"b{i}"] = round(len(s) / sr, 3)
        json.dump(durs, open(f"{out}/durations.json", "w"), indent=1)
        print(vid, round(sum(durs.values()), 1), "s speech")
