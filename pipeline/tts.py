"""Generate narration wavs + durations for each language."""
import json, os, sys, wave, subprocess
import numpy as np
import soundfile as sf
from lines import NARRATION

M = "/home/claude/tts_models"
OUT = "/home/claude/short/audio"


def to48k(src, dst):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", src, "-ar", "48000", "-ac", "1", dst], check=True)


def gen_ru(lines):
    from piper import PiperVoice
    from piper.config import SynthesisConfig
    v = PiperVoice.load(f"{M}/ru-irinia-medium.onnx")
    cfg = SynthesisConfig(length_scale=0.84)
    for k, text in lines.items():
        tmp = f"{OUT}/ru/{k}_raw.wav"
        with wave.open(tmp, "wb") as w:
            v.synthesize_wav(text, w, syn_config=cfg)
        to48k(tmp, f"{OUT}/ru/{k}.wav")
        os.remove(tmp)


KOKORO = {"en": ("af_heart", "en-us", 1.12), "es": ("ef_dora", "es", 1.08)}


def gen_kokoro(lines, lang):
    from kokoro_onnx import Kokoro
    voice, code, speed = KOKORO[lang]
    k_ = Kokoro(f"{M}/kokoro-v1.0.onnx", f"{M}/voices-v1.0.bin")
    for k, text in lines.items():
        samples, sr = k_.create(text, voice=voice, speed=speed, lang=code)
        tmp = f"{OUT}/{lang}/{k}_raw.wav"
        sf.write(tmp, samples, sr)
        to48k(tmp, f"{OUT}/{lang}/{k}.wav")
        os.remove(tmp)


def trim_silence(path, thr=0.01):
    x, sr = sf.read(path)
    idx = np.where(np.abs(x) > thr)[0]
    if len(idx):
        a = max(0, idx[0] - int(0.02 * sr)); b = min(len(x), idx[-1] + int(0.05 * sr))
        x = x[a:b]
    sf.write(path, x, sr)
    return len(x) / sr


if __name__ == "__main__":
    for lang in sys.argv[1:]:
        os.makedirs(f"{OUT}/{lang}", exist_ok=True)
        gen_ru(NARRATION[lang]) if lang == "ru" else gen_kokoro(NARRATION[lang], lang)
        durs = {k: round(trim_silence(f"{OUT}/{lang}/{k}.wav"), 3) for k in NARRATION[lang]}
        json.dump(durs, open(f"{OUT}/{lang}/durations.json", "w"), indent=1)
        print(lang, round(sum(durs.values()), 1), "s of speech")
