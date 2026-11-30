"""Build the audio track (narration + synthesized SFX) from scene cue logs."""
import json, subprocess, sys
import numpy as np
import soundfile as sf

SR = 48000
ROOT = "/home/claude/short"
SCENES = ["S1Hook", "S2Brute", "S3Growth", "S4Dict", "S5Defend"]
rng = np.random.default_rng(7)


def env(n, decay):
    t = np.arange(n) / SR
    return np.exp(-t / decay)


def click(level=0.18):
    n = int(0.012 * SR)
    x = rng.standard_normal(n) * env(n, 0.0025)
    x = np.diff(x, prepend=0)  # brighten
    return level * x / (np.abs(x).max() + 1e-9)


def tone(freqs, dur, decay, level):
    n = int(dur * SR); t = np.arange(n) / SR
    x = sum(np.sin(2 * np.pi * f * t) / (i + 1) for i, f in enumerate(freqs))
    x *= env(n, decay)
    x[: int(0.004 * SR)] *= np.linspace(0, 1, int(0.004 * SR))
    return level * x / np.abs(x).max()


def sfx(kind, **kw):
    if kind == "type":
        n, dur = kw["n"], kw["dur"]
        out = np.zeros(int((dur + 0.05) * SR))
        for i in range(n):
            c = click(0.14 + 0.04 * rng.random())
            s = int((i * dur / n + rng.uniform(-0.01, 0.01)) * SR)
            s = max(0, s); out[s:s + len(c)] += c
        return out
    if kind == "ticks":
        dur = kw["dur"]
        out = np.zeros(int((dur + 0.05) * SR))
        t = 0.0; gap = 0.09
        while t < dur:
            c = click(0.08); s = int(t * SR); out[s:s + len(c)] += c
            gap = max(0.025, gap * 0.95); t += gap
        return out
    if kind == "ding":
        return tone([1318.5, 1975.5, 2637], 0.7, 0.18, 0.22)
    if kind == "pop":
        n = int(0.07 * SR); t = np.arange(n) / SR
        f = np.linspace(380, 900, n)
        return 0.2 * np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, 0.02)
    if kind == "rise":
        dur = kw["dur"]; n = int(dur * SR)
        base = 220 * 2 ** (kw.get("pitch", 0) / 6)
        f = np.linspace(base, base * 2.2, n)
        x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.linspace(0.2, 1, n) * env(n, dur)
        return 0.09 * x
    if kind == "buzz":
        n = int(0.45 * SR); t = np.arange(n) / SR
        x = np.sign(np.sin(2 * np.pi * 92 * t)) * 0.6 + np.sin(2 * np.pi * 46 * t)
        x *= env(n, 0.16)
        return 0.22 * x / np.abs(x).max()
    if kind == "alert":
        a = tone([660, 990], 0.16, 0.08, 0.16); b = tone([523, 784], 0.25, 0.12, 0.16)
        return np.concatenate([a, b])
    raise ValueError(kind)


def dur_of(path):
    return float(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path]))


def build(lang, vdir):
    offsets, off = {}, 0.0
    for s in SCENES:
        offsets[s] = off; off += dur_of(f"{vdir}/{s}.mp4")
    voice = np.zeros(int((off + 0.5) * SR)); fx = np.zeros_like(voice)

    def place(buf, x, t):
        s = int(t * SR); e = min(len(buf), s + len(x)); buf[s:e] += x[: e - s]

    for s in SCENES:
        for m in json.load(open(f"{ROOT}/timing/{lang}/{s}.json")):
            t = offsets[s] + m["t"]
            if m["type"] == "voice":
                v, sr = sf.read(f"{ROOT}/audio/{lang}/{m['key']}.wav"); assert sr == SR
                place(voice, v / (np.abs(v).max() + 1e-9) * 0.85, t)
            else:
                kw = {k: v for k, v in m.items() if k not in ("type", "kind", "t")}
                place(fx, sfx(m["kind"], **kw), t)
    # light ducking: lower SFX while voice is active
    win = int(0.05 * SR)
    venv = np.convolve(np.abs(voice), np.ones(win) / win, mode="same")
    duck = 1 - 0.45 * np.clip(venv / 0.08, 0, 1)
    mix = voice + fx * duck
    mix = np.tanh(mix * 1.1) * 0.95
    out = f"{ROOT}/mix_{lang}.wav"
    sf.write(out, mix[: int(off * SR)], SR)
    return out


if __name__ == "__main__":
    lang, vdir = sys.argv[1], sys.argv[2]
    print(build(lang, vdir))
