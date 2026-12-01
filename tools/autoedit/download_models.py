"""Download the speech models autoedit needs into ./models (about 830 MB, one time)."""
import os, tarfile, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
M = os.path.join(HERE, "models")
BASE = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/"
os.makedirs(M, exist_ok=True)

vad = os.path.join(M, "silero_vad.onnx")
if not os.path.exists(vad):
    print("downloading voice detector…")
    urllib.request.urlretrieve(BASE + "silero_vad.onnx", vad)

wd = os.path.join(M, "sherpa-onnx-whisper-base")
if not os.path.exists(os.path.join(wd, "base-encoder.int8.onnx")):
    print("downloading Whisper base (auto captions)…")
    arc = os.path.join(M, "whisper-base.tar.bz2")
    urllib.request.urlretrieve(BASE + "sherpa-onnx-whisper-base.tar.bz2", arc)
    with tarfile.open(arc) as t:
        t.extractall(M)
    os.remove(arc)
    for f in ("base-encoder.onnx", "base-decoder.onnx"):  # keep only the int8 versions
        p = os.path.join(wd, f)
        if os.path.exists(p):
            os.remove(p)
pk = os.path.join(M, "sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8")
if not os.path.exists(os.path.join(pk, "tokens.txt")):
    print("downloading Parakeet v3 (exact word timing, ~670 MB)…")
    arc = os.path.join(M, "parakeet.tar.bz2")
    urllib.request.urlretrieve(BASE + "sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8.tar.bz2", arc)
    with tarfile.open(arc) as t:
        t.extractall(M)
    os.remove(arc)
print("models ready in", M)
