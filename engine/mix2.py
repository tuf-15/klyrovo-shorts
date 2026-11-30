"""Audio track for one engine video: python3 mix2.py <video_id> <video.mp4>"""
import json, os, sys, subprocess
import numpy as np
import soundfile as sf

sys.path.insert(0, "/home/claude/short")
from mix import sfx, SR  # reuse the synthesized sound effects

ROOT = os.path.dirname(os.path.abspath(__file__))


def dur_of(p):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                          "-of", "csv=p=0", p]))


def build(vid, video):
    total = dur_of(video)
    voice = np.zeros(int((total + 1) * SR)); fx = np.zeros_like(voice)

    def place(buf, x, t):
        s = int(t * SR); e = min(len(buf), s + len(x)); buf[s:e] += x[: e - s]

    for m in json.load(open(f"{ROOT}/timing/{vid}.json")):
        if m["type"] == "voice":
            v, sr = sf.read(f"{ROOT}/audio/{vid}/{m['key']}.wav"); assert sr == SR
            place(voice, v / (np.abs(v).max() + 1e-9) * 0.85, m["t"])
        else:
            kw = {k: v for k, v in m.items() if k not in ("type", "kind", "t")}
            place(fx, sfx(m["kind"], **kw), m["t"])
    win = int(0.05 * SR)
    venv = np.convolve(np.abs(voice), np.ones(win) / win, mode="same")
    mix = voice + fx * (1 - 0.45 * np.clip(venv / 0.08, 0, 1))
    mix = np.tanh(mix * 1.1) * 0.95
    out = f"{ROOT}/build/{vid}.wav"
    sf.write(out, mix[: int(total * SR)], SR)
    return out


if __name__ == "__main__":
    print(build(sys.argv[1], sys.argv[2]))
