#!/usr/bin/env python3
"""
autoedit — turn raw phone footage + voice into a finished vertical Short.

Two modes:
  * Talking clip:  autoedit.py talk.mp4 -o out.mp4
      cuts the pauses out of the clip itself, punch-in zoom on every cut.
  * Voice-over + b-roll:  autoedit.py street1.mp4 shop.mp4 --voice voice.m4a -o out.mp4
      cuts the pauses out of the voice, lays the clips over it as fast shots
      with slow zooms.

Extras: --script text.txt (exact captions), --hook "TEXT", --music bed.mp3,
--fit blur (keep whole landscape frame), --no-captions, --lang ru|en|et.

Needs: ffmpeg/ffprobe on PATH, Python packages numpy, opencv-python-headless,
pillow, soundfile, sherpa-onnx (only for voice detection / captions without a script).
"""
import argparse, json, os, re, shutil, subprocess, sys, tempfile
import numpy as np
import soundfile as sf
import cv2
from PIL import Image, ImageDraw, ImageFont

W, H, FPS, SR = 1080, 1920, 30, 48000
HERE = os.path.dirname(os.path.abspath(__file__))
MODELS = os.environ.get("AUTOEDIT_MODELS", os.path.join(HERE, "models"))


# --------------------------------------------------------------------------- utils
def run(cmd, **kw):
    return subprocess.run(cmd, check=True, **kw)


def probe(path):
    out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries",
                                   "stream=codec_type,width,height:stream_side_data=rotation:format=duration",
                                   "-of", "json", path])
    d = json.loads(out)
    v = next((s for s in d["streams"] if s["codec_type"] == "video"), None)
    has_audio = any(s["codec_type"] == "audio" for s in d["streams"])
    w, h = (v["width"], v["height"]) if v else (0, 0)
    rot = 0
    for sd in (v or {}).get("side_data_list", []) or []:
        rot = int(sd.get("rotation", 0) or 0)
    if abs(rot) in (90, 270):
        w, h = h, w
    return dict(w=w, h=h, dur=float(d["format"]["duration"]), audio=has_audio)


def load_audio(path, sr):
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", str(sr),
                        "-f", "f32le", "-"], check=True, capture_output=True)
    return np.frombuffer(p.stdout, dtype=np.float32).copy()


# --------------------------------------------------------------------------- speech
def speech_segments(x16, pad=0.10, merge_gap=0.28, min_len=0.25):
    """Return [(start, end)] of speech in a 16 kHz mono signal (seconds)."""
    segs = []
    vad_path = os.path.join(MODELS, "silero_vad.onnx")
    try:
        import sherpa_onnx
        cfg = sherpa_onnx.VadModelConfig()
        cfg.silero_vad.model = vad_path
        cfg.silero_vad.threshold = 0.45
        cfg.silero_vad.min_silence_duration = 0.25
        cfg.silero_vad.min_speech_duration = 0.15
        cfg.sample_rate = 16000
        vad = sherpa_onnx.VoiceActivityDetector(cfg, buffer_size_in_seconds=600)
        win = cfg.silero_vad.window_size
        for i in range(0, len(x16), win):
            vad.accept_waveform(x16[i:i + win])
            while not vad.empty():
                s = vad.front.start / 16000
                segs.append((s, s + len(vad.front.samples) / 16000)); vad.pop()
        vad.flush()
        while not vad.empty():
            s = vad.front.start / 16000
            segs.append((s, s + len(vad.front.samples) / 16000)); vad.pop()
    except Exception as e:  # fallback: energy gate
        print("  (VAD model unavailable, using energy gate:", e, ")")
        hop = 160
        rms = np.sqrt(np.convolve(x16 ** 2, np.ones(400) / 400, mode="same")[::hop] + 1e-12)
        thr = max(0.012, np.percentile(rms, 30) * 3)
        on = rms > thr
        start = None
        for i, v in enumerate(on):
            t = i * hop / 16000
            if v and start is None:
                start = t
            if not v and start is not None:
                segs.append((start, t)); start = None
        if start is not None:
            segs.append((start, len(x16) / 16000))
    dur = len(x16) / 16000
    segs = [(max(0, a - pad), min(dur, b + pad)) for a, b in segs if b - a >= min_len * 0.5]
    merged = []
    for a, b in sorted(segs):
        if merged and a - merged[-1][1] < merge_gap:
            merged[-1] = (merged[-1][0], max(b, merged[-1][1]))
        else:
            merged.append((a, b))
    return [(a, b) for a, b in merged if b - a >= min_len]


def stitch(x48, segs, fade=0.012):
    """Concatenate speech segments with tiny fades. Returns audio + new-time map."""
    parts, tmap, t = [], [], 0.0
    nf = int(fade * SR)
    for a, b in segs:
        p = x48[int(a * SR):int(b * SR)].copy()
        if len(p) > 2 * nf:
            p[:nf] *= np.linspace(0, 1, nf); p[-nf:] *= np.linspace(1, 0, nf)
        parts.append(p)
        tmap.append((a, b, t))
        t += len(p) / SR
    return (np.concatenate(parts) if parts else np.zeros(1, np.float32)), tmap


def transcribe(x16, segs, lang):
    """Whisper per speech segment -> [(word, t0, t1)] on the ORIGINAL time axis."""
    import sherpa_onnx
    d = os.path.join(MODELS, "sherpa-onnx-whisper-base")
    rec = sherpa_onnx.OfflineRecognizer.from_whisper(
        encoder=f"{d}/base-encoder.int8.onnx", decoder=f"{d}/base-decoder.int8.onnx",
        tokens=f"{d}/base-tokens.txt", language=lang, task="transcribe")
    words = []
    for a, b in segs:
        st = rec.create_stream()
        st.accept_waveform(16000, x16[int(a * 16000):int(b * 16000)])
        rec.decode_stream(st)
        words += spread(join_dashes(st.result.text.split()), a, b)
    return words


def spread(tokens, a, b):
    """Distribute words over [a, b] proportionally to their length."""
    if not tokens:
        return []
    w = np.array([len(t) + 2 for t in tokens], float)
    edges = a + (b - a) * np.concatenate([[0], np.cumsum(w) / w.sum()])
    return [(t, edges[i], edges[i + 1]) for i, t in enumerate(tokens)]


def script_words(text, segs):
    """Lay the script's words over the speech segments (original time axis)."""
    tokens = join_dashes(text.split())
    total = sum(b - a for a, b in segs)
    if not tokens or total <= 0:
        return []
    w = np.array([len(t) + 2 for t in tokens], float)
    cum = np.concatenate([[0], np.cumsum(w) / w.sum()]) * total

    def at(x):  # speech-time -> original time
        acc = 0.0
        for a, b in segs:
            if x <= acc + (b - a) + 1e-9:
                return a + (x - acc)
            acc += b - a
        return segs[-1][1]
    return [(t, at(cum[i]), at(cum[i + 1])) for i, t in enumerate(tokens)]


def join_dashes(tokens):
    out = []
    for t in tokens:
        if t in ("—", "–", "-"):
            continue
        out.append(t)
    return out


def _key(w):
    return re.sub(r"[^a-zа-яёõäöüšž0-9]", "", w.lower().replace("ё", "е"))


def align_script(text, segs, x16, lang, verbose=True):
    """Assign the script to the speech segments in order (Whisper + dynamic programming).
    Every script word ends up under the segment where it is spoken; a segment that gets no
    words and repeats the next one (a flub/retake) is dropped from the audio.
    Returns (kept_segments, words_on_original_time_axis)."""
    import difflib, sherpa_onnx
    d = os.path.join(MODELS, "sherpa-onnx-whisper-base")
    rec = sherpa_onnx.OfflineRecognizer.from_whisper(
        encoder=f"{d}/base-encoder.int8.onnx", decoder=f"{d}/base-decoder.int8.onnx",
        tokens=f"{d}/base-tokens.txt", language=lang, task="transcribe")
    toks = join_dashes(text.split())
    keys = [_key(t) for t in toks]
    hyps, hks = [], []
    for a, b in segs:
        st = rec.create_stream(); st.accept_waveform(16000, x16[int(a * 16000):int(b * 16000)])
        rec.decode_stream(st)
        h = st.result.text.strip()
        hyps.append(h); hks.append(" ".join(k for k in (_key(w) for w in h.split()) if k))
    n, L, CAP = len(segs), len(toks), 45
    memo = {}
    total_chars = sum(len(k) for k in keys)
    total_time = sum(b - a for a, b in segs)
    rate = total_chars / max(total_time, 1e-6)

    def score(i, a, b):
        if (i, a, b) in memo:
            return memo[(i, a, b)]
        hk = hks[i]
        sk = " ".join(k for k in keys[a:b] if k)
        if not sk:
            v = -0.5 * len(hk) - (0.0 if a == b else 2.0 * (b - a) if not hk else 0.0)
        else:
            m = sum(bl.size for bl in difflib.SequenceMatcher(None, hk, sk, autojunk=False).get_matching_blocks())
            v = m - 0.5 * (len(hk) - m) - 0.5 * (len(sk) - m)
        expect = rate * (segs[i][1] - segs[i][0])
        v -= 0.25 * abs(sum(len(k) for k in keys[a:b]) - expect)
        memo[(i, a, b)] = v
        return v
    NEG = -1e18
    dp = [[NEG] * (L + 1) for _ in range(n + 1)]
    bk = [[0] * (L + 1) for _ in range(n + 1)]
    dp[0][0] = 0.0
    for i in range(n):
        for a in range(L + 1):
            if dp[i][a] == NEG:
                continue
            for b in range(a, min(L, a + CAP) + 1):
                v = dp[i][a] + score(i, a, b)
                if v > dp[i + 1][b]:
                    dp[i + 1][b] = v; bk[i + 1][b] = a
    spans, b = [None] * n, L
    if dp[n][L] == NEG:
        raise RuntimeError("script too long for the speech")
    for i in range(n, 0, -1):
        a = bk[i][b]; spans[i - 1] = (a, b); b = a
    dropped = set()
    for i, (a, b) in enumerate(spans):
        if a == b and hks[i]:
            nxt = next((j for j in range(i + 1, n) if spans[j][1] > spans[j][0]), None)
            if nxt is not None:
                r = difflib.SequenceMatcher(None, hks[i], hks[nxt][:len(hks[i]) + 6]).ratio()
                if r >= 0.5:
                    dropped.add(i)
    kept = [segs[i] for i in range(n) if i not in dropped]
    words = []
    for i, (a, b) in enumerate(spans):
        tag = "DROP retake" if i in dropped else ("no caption" if a == b else "")
        if verbose:
            print(f"    part {i}: '{hyps[i][:34]}' -> '{' '.join(toks[a:b])[:40]}' {tag}")
        if i not in dropped and b > a:
            words += spread(toks[a:b], *segs[i])
    return kept, words


PARAKEET = "sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8"
NUMWORDS = set("""zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen
sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety hundred thousand million
and""".split())


def asr_words(x16):
    """Parakeet (25 languages incl. en/ru/et) -> [(word, start, end)] with real per-word timing."""
    import sherpa_onnx
    d = os.path.join(MODELS, PARAKEET)
    rec = sherpa_onnx.OfflineRecognizer.from_transducer(
        encoder=f"{d}/encoder.int8.onnx", decoder=f"{d}/decoder.int8.onnx", joiner=f"{d}/joiner.int8.onnx",
        tokens=f"{d}/tokens.txt", model_type="nemo_transducer", num_threads=max(1, os.cpu_count() or 1))
    st = rec.create_stream(); st.accept_waveform(16000, x16); rec.decode_stream(st)
    r = st.result
    words = []
    for tok, t in zip(r.tokens, r.timestamps):
        if tok.startswith(" ") or not words:
            words.append([tok.strip(), t, t])
        else:
            words[-1][0] += tok
        words[-1][2] = t
    out = []
    for i, (w, a, b) in enumerate(words):
        nxt = words[i + 1][1] if i + 1 < len(words) else b + 0.4
        out.append((w, a, min(max(b + 0.12, a + 0.12), nxt)))
    return [(w, a, b) for w, a, b in out if _key(w)]


def _merge_numbers(words):
    """Collapse spoken number words ('two thousand two hundred forty three') into one NUM token."""
    out = []
    for w, a, b in words:
        k = _key(w)
        isnum = any(c.isdigit() for c in k) or k in NUMWORDS
        if isnum and out and out[-1][3] and not (k == "and" and not out[-1][3]):
            out[-1] = (out[-1][0] + " " + w, out[-1][1], b, True)
        else:
            out.append((w, a, b, isnum and k != "and"))
    return out


def word_align(text, x16, segs, verbose=True):
    """Exact captions: match script words to recognised words (with real timings).
    Recognised runs that aren't in the script and repeat what follows (flubs/retakes) are cut out.
    Returns (kept_segments, words_on_original_time_axis)."""
    import difflib
    toks = join_dashes(text.split())
    sk = [_key(t) for t in toks]
    snum = [any(c.isdigit() for c in k) for k in sk]
    aw = _merge_numbers(asr_words(x16))
    ak = [_key(w) if not isn else "#" for w, _, _, isn in aw]
    n, m = len(toks), len(aw)

    def sim(i, j):
        if snum[i] or ak[j] == "#":
            return 1.0 if (snum[i] and ak[j] == "#") else 0.0
        if not sk[i]:
            return 0.0
        return difflib.SequenceMatcher(None, sk[i], ak[j], autojunk=False).ratio()
    GS, GA = -0.45, -0.35
    D = np.zeros((n + 1, m + 1)); P = np.zeros((n + 1, m + 1), np.int8)
    D[1:, 0] = GS * np.arange(1, n + 1); P[1:, 0] = 1
    D[0, 1:] = GA * np.arange(1, m + 1); P[0, 1:] = 2
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            c = (D[i - 1, j - 1] + 2 * sim(i - 1, j - 1) - 0.8, D[i - 1, j] + GS, D[i, j - 1] + GA)
            P[i, j] = int(np.argmax(c)); D[i, j] = c[P[i, j]]
    match = {}
    i, j = n, m
    while i > 0 or j > 0:
        if i > 0 and j > 0 and P[i, j] == 0:
            if sim(i - 1, j - 1) >= 0.45:
                match[i - 1] = j - 1
            i, j = i - 1, j - 1
        elif i > 0 and (j == 0 or P[i, j] == 1):
            i -= 1
        else:
            j -= 1
    used = set(match.values())
    # flubs: unmatched recognised runs that repeat the words right after them
    cuts, j = [], 0
    while j < m:
        if j in used:
            j += 1; continue
        k = j
        while k < m and k not in used:
            k += 1
        run = " ".join(ak[j:k]); after = " ".join(ak[k:k + (k - j) + 1])
        r = difflib.SequenceMatcher(None, run, after[:len(run) + 4]).ratio() if after else 0
        if k < m and r >= 0.55:
            cuts.append((aw[j][1] - 0.04, aw[k][1] - 0.06))
            if verbose:
                print(f"    cut retake: '{' '.join(w for w, *_ in aw[j:k])}'")
        j = k
    # times for every script word
    times = [None] * n
    for i_, j_ in match.items():
        times[i_] = (aw[j_][1], aw[j_][2])
    known = [i_ for i_ in range(n) if times[i_]]
    if not known:
        raise RuntimeError("could not match the script to the speech")
    for i_ in range(n):
        if times[i_]:
            continue
        prev = max((k for k in known if k < i_), default=None)
        nxt = min((k for k in known if k > i_), default=None)
        a = times[prev][1] if prev is not None else max(0.0, times[nxt][0] - 0.5)
        b = times[nxt][0] if nxt is not None else times[prev][1] + 0.6
        lo = prev if prev is not None else -1
        hi = nxt if nxt is not None else n
        span = hi - lo - 1
        k_ = i_ - lo - 1
        step = max(0.05, (b - a) / max(span, 1))
        times[i_] = (a + k_ * step, a + (k_ + 1) * step)
    words = [(toks[i_], times[i_][0], times[i_][1]) for i_ in range(n)]
    if verbose:
        print(f"    matched {len(match)}/{n} script words to speech")
    # remove cut regions from the speech segments
    kept = []
    for a, b in segs:
        parts = [(a, b)]
        for ca, cb in cuts:
            nxt_parts = []
            for pa, pb in parts:
                if cb <= pa or ca >= pb:
                    nxt_parts.append((pa, pb))
                else:
                    if ca > pa + 0.05:
                        nxt_parts.append((pa, ca))
                    if cb < pb - 0.05:
                        nxt_parts.append((cb, pb))
            parts = nxt_parts
        kept += parts
    # keep caption words inside kept audio
    words = [(w, max(t0, next((ka for ka, kb in kept if ka <= t0 + 1e-6 <= kb + 0.3), t0)), t1)
             for w, t0, t1 in words]
    return kept, words


def remap(words, tmap):
    out = []
    for w, t0, t1 in words:
        best = None
        for a, b, n in tmap:
            if a - 1e-6 <= t0 <= b + 1e-6:
                best = (a, b, n); break
            d = a - t0 if t0 < a else t0 - b
            if best is None or d < best[3]:
                best = (a, b, n, d)
        a, b, n = best[:3]
        t0c = min(max(t0, a), b)
        out.append((w, n + (t0c - a), n + (min(max(t1, t0c + 0.05), b) - a)))
    return out


# --------------------------------------------------------------------------- captions
def find_font(prefer=None):
    cands = [prefer, os.path.join(HERE, "fonts", "Montserrat[wght].ttf"),
             "/usr/share/fonts/truetype/google-fonts/ofl/montserrat/Montserrat[wght].ttf",
             os.path.join(HERE, "fonts", "Inter-Black.otf"), "/usr/share/fonts/opentype/inter/Inter-Black.otf",
             "C:/Windows/Fonts/arialbd.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"]
    for c in cands:
        if c and os.path.exists(c):
            return c
    raise SystemExit("No bold font found; pass --font path/to/font.ttf")


def load_font(path, size, weight="ExtraBold"):
    f = ImageFont.truetype(path, size)
    try:
        f.set_variation_by_name(weight)
    except Exception:
        pass
    return f


def chunk_words(words, max_words=3, max_chars=16, max_gap=0.35):
    chunks, cur = [], []
    for w in words:
        if cur and (len(cur) >= max_words or sum(len(x[0]) + 1 for x in cur) + len(w[0]) > max_chars
                    or w[1] - cur[-1][2] > max_gap or re.search(r"[.!?…]$", cur[-1][0])):
            chunks.append(cur); cur = []
        cur.append(w)
    if cur:
        chunks.append(cur)
    return chunks


class Captions:
    """Pre-renders caption states (chunk, active word) as RGBA overlays."""

    def __init__(self, words, font_path, y_frac=0.63, size=100, hi=(255, 214, 10), upper=True):
        self.chunks = chunk_words(words)
        self.fontpath = font_path
        self.font = load_font(font_path, size)
        self.big = load_font(font_path, int(size * 1.08))
        self.y = int(H * y_frac)
        self.hi, self.upper = hi, upper
        self.cache = {}

    def state(self, t):
        for ci, ch in enumerate(self.chunks):
            nxt = self.chunks[ci + 1][0][1] if ci + 1 < len(self.chunks) else 1e9
            end = ch[-1][2] + 0.12
            if nxt - ch[-1][2] < 0.7:  # short gap: keep the chunk on screen until the next one
                end = nxt
            if ch[0][1] - 0.02 <= t < min(end, nxt):
                wi = max(i for i, w in enumerate(ch) if w[1] - 0.02 <= t) if any(w[1] - 0.02 <= t for w in ch) else 0
                return ci, wi
        return None

    def render(self, ci, wi):
        key = (ci, wi)
        if key in self.cache:
            return self.cache[key]
        ch = self.chunks[ci]
        toks = [(w[0].upper() if self.upper else w[0]) for w in ch]
        img = Image.new("RGBA", (W, 400), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        fonts = [self.big if i == wi else self.font for i in range(len(toks))]
        space = int(self.font.size * 0.28)
        widths = [d.textlength(t, font=f) for t, f in zip(toks, fonts)]
        total = sum(widths) + space * (len(toks) - 1)
        # wrap to two lines if too wide
        lines = [list(range(len(toks)))]
        if total > W * 0.86 and len(toks) > 1:
            half = (len(toks) + 1) // 2
            lines = [list(range(half)), list(range(half, len(toks)))]
        maxw = max(sum(widths[i] for i in idx) + space * (len(idx) - 1) for idx in lines)
        if maxw > W * 0.9:  # long words: shrink this caption to fit
            k = W * 0.9 / maxw
            fonts = [load_font(self.fontpath, int(f.size * k)) for f in fonts]
            widths = [d.textlength(t, font=f) for t, f in zip(toks, fonts)]
            space = int(space * k)
        lh = int(fonts[0].size * 1.18)
        y0 = 200 - lh * len(lines) // 2
        for li, idx in enumerate(lines):
            lw = sum(widths[i] for i in idx) + space * (len(idx) - 1)
            x = (W - lw) / 2
            for i in idx:
                col = self.hi + (255,) if i == wi else (255, 255, 255, 255)
                d.text((x, y0 + li * lh), toks[i], font=fonts[i], fill=col,
                       stroke_width=max(6, self.font.size // 11), stroke_fill=(0, 0, 0, 255))
                x += widths[i] + space
        shadow = img.split()[3].point(lambda a: a * 0.55)
        sh = Image.new("RGBA", img.size, (0, 0, 0, 0)); sh.putalpha(shadow)
        out = Image.new("RGBA", img.size); out.alpha_composite(sh, (0, 6)); out.alpha_composite(img)
        arr = np.array(out)[:, :, [2, 1, 0, 3]]  # RGBA -> BGRA (frames are BGR)
        self.cache[key] = arr
        return arr


def hook_overlay(text, font_path):
    f = load_font(font_path, 72, "ExtraBold")
    d0 = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    words, lines, cur = text.split(), [], ""
    for w in words:
        test = (cur + " " + w).strip()
        if d0.textlength(test, font=f) > W * 0.78 and cur:
            lines.append(cur); cur = w
        else:
            cur = test
    lines.append(cur)
    lh = 90
    box_w = int(max(d0.textlength(l, font=f) for l in lines) + 70)
    box_h = lh * len(lines) + 50
    img = Image.new("RGBA", (W, box_h + 20), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    x0 = (W - box_w) // 2
    d.rounded_rectangle([x0, 0, x0 + box_w, box_h], radius=22, fill=(255, 255, 255, 245))
    for i, l in enumerate(lines):
        lw = d.textlength(l, font=f)
        d.text(((W - lw) / 2, 22 + i * lh), l, font=f, fill=(10, 10, 10, 255))
    return np.array(img)[:, :, [2, 1, 0, 3]]


def alpha_blit(frame, ov, y):
    h = ov.shape[0]
    y0, y1 = max(0, y), min(H, y + h)
    if y1 <= y0:
        return
    o = ov[y0 - y:y1 - y]
    a = o[:, :, 3:4].astype(np.float32) / 255.0
    frame[y0:y1] = (frame[y0:y1] * (1 - a) + o[:, :, :3] * a).astype(np.uint8)


# --------------------------------------------------------------------------- video
class Source:
    """Reads frames of a clip (cover-scaled with headroom for zooms) from time t0."""

    def __init__(self, path, info, fit, headroom=1.25):
        self.path, self.info, self.fit, self.hr = path, info, fit, headroom

    def frames(self, t0, n):
        cw, ch = int(W * self.hr) // 2 * 2, int(H * self.hr) // 2 * 2
        if self.fit == "blur" and self.info["w"] > self.info["h"]:
            vf = (f"split[a][b];[a]scale={cw}:{ch}:force_original_aspect_ratio=increase,crop={cw}:{ch},"
                  f"boxblur=30:2,eq=brightness=-0.08[bg];[b]scale={cw}:-2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2")
        else:
            vf = f"scale={cw}:{ch}:force_original_aspect_ratio=increase,crop={cw}:{ch}"
        cmd = ["ffmpeg", "-v", "error", "-ss", f"{t0:.3f}", "-i", self.path, "-frames:v", str(n),
               "-vf", vf + f",fps={FPS}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE)
        size = cw * ch * 3
        last = None
        for _ in range(n):
            buf = p.stdout.read(size)
            if len(buf) < size:
                if last is None:
                    last = np.zeros((ch, cw, 3), np.uint8)
                yield last
                continue
            last = np.frombuffer(buf, np.uint8).reshape(ch, cw, 3)
            yield last
        p.stdout.close(); p.wait()


def zoom_frame(img, s):
    """Scale a headroom frame by s around its centre into a W x H output (sub-pixel smooth)."""
    ih, iw = img.shape[:2]
    M = np.float32([[s, 0, W / 2 - s * iw / 2], [0, s, H / 2 - s * ih / 2]])
    return cv2.warpAffine(img, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


def plan_broll(T, sources, segs_new, rng):
    """Shots over the stitched timeline [0,T]: ~1.6-2.8 s, cut near segment joins."""
    joins = sorted(set([0.0] + [n for _, _, n in segs_new] + [T]))
    shots, t, k = [], 0.0, 0
    offsets = [0.0] * len(sources)
    while t < T - 0.05:
        target = t + rng.uniform(1.6, 2.6)
        near = [j for j in joins if target - 0.5 <= j <= target + 0.6 and j > t + 1.0]
        end = min(T, near[0] if near else target)
        if T - end < 0.9:
            end = T
        si = k % len(sources)
        src = sources[si]
        d = end - t
        avail = max(0.0, src.info["dur"] - d - 0.1)
        start = offsets[si] % (avail + 1e-6) if avail > 0 else 0.0
        offsets[si] += d + rng.uniform(0.5, 2.0)
        zin = k % 2 == 0
        shots.append(dict(src=si, s=start, t=t, d=d, z0=1.0 if zin else 1.12, z1=1.12 if zin else 1.0))
        t, k = end, k + 1
    return shots


def sentence_ranges(words, T):
    """Start/end of each sentence on the stitched timeline, from caption words."""
    starts, new = [], True
    for w, t0, t1 in words:
        if new:
            starts.append(t0); new = False
        if re.search(r"[.!?…]$", w):
            new = True
    starts[0] = 0.0
    return [(st, starts[i + 1] if i + 1 < len(starts) else T) for i, st in enumerate(starts)]


def plan_sentences(ranges, plan, sources, rng, shot=2.3):
    """One clip list per sentence: shots follow what is being said."""
    shots, k = [], 0
    offsets = [0.0] * len(sources)
    for (a, b), clips in zip(ranges, plan):
        clips = clips if isinstance(clips, list) else [clips]
        n = max(1, int(round((b - a) / shot)))
        n = max(n, min(len(clips), int((b - a) // 1.2) or 1))
        d = (b - a) / n
        for j in range(n):
            si = clips[j % len(clips)]
            src = sources[si]
            avail = max(0.0, src.info["dur"] - d - 0.1)
            start = offsets[si] % (avail + 1e-6) if avail > 0 else 0.0
            offsets[si] += d + rng.uniform(0.3, 1.2)
            zin = k % 2 == 0
            shots.append(dict(src=si, s=start, t=a + j * d, d=d,
                              z0=1.0 if zin else 1.12, z1=1.12 if zin else 1.0))
            k += 1
    return shots


def plan_talk(tmap, src_index=0):
    shots = []
    for i, (a, b, n) in enumerate(tmap):
        z = 1.0 if i % 2 == 0 else 1.14
        shots.append(dict(src=src_index, s=a, t=n, d=b - a, z0=z, z1=z + 0.02))
    return shots


# --------------------------------------------------------------------------- audio
def master(voice_wav, music, out_wav, T):
    if music:
        fc = ("[0:a]highpass=f=80,acompressor=threshold=-20dB:ratio=3:attack=5:release=120,asplit=2[v][sc];"
              f"[1:a]aloop=loop=-1:size=2e9,atrim=0:{T:.3f},volume=-14dB[m];"
              "[m][sc]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=300[md];"
              "[v][md]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[a]")
        run(["ffmpeg", "-y", "-v", "error", "-i", voice_wav, "-i", music, "-filter_complex", fc,
             "-map", "[a]", "-ar", str(SR), out_wav])
    else:
        run(["ffmpeg", "-y", "-v", "error", "-i", voice_wav, "-af",
             "highpass=f=80,acompressor=threshold=-20dB:ratio=3:attack=5:release=120,loudnorm=I=-14:TP=-1.5:LRA=11",
             "-ar", str(SR), out_wav])


# --------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description="Raw footage -> finished vertical Short")
    ap.add_argument("clips", nargs="+", help="video clips (phone footage)")
    ap.add_argument("-o", "--out", default="short.mp4")
    ap.add_argument("--voice", help="separate voice-over audio (b-roll mode)")
    ap.add_argument("--script", help="text file with the exact words spoken (best captions)")
    ap.add_argument("--hook", help="big text box during the first seconds")
    ap.add_argument("--hook-seconds", type=float, default=2.8)
    ap.add_argument("--music", help="background music file (auto-ducked under voice)")
    ap.add_argument("--fit", choices=["cover", "blur"], default="cover",
                    help="cover = fill the vertical frame (crop); blur = whole landscape frame on blurred bg")
    ap.add_argument("--lang", default="ru", help="speech language for auto captions (ru, en, et, ...)")
    ap.add_argument("--no-captions", action="store_true")
    ap.add_argument("--no-cut", action="store_true", help="keep pauses")
    ap.add_argument("--no-align", action="store_true", help="spread script captions evenly instead of matching speech")
    ap.add_argument("--progress-bar", action="store_true")
    ap.add_argument("--plan", help='JSON: clip indexes per script sentence, e.g. [[0,1],[2],[3]] (b-roll mode)')
    ap.add_argument("--font")
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    rng = np.random.default_rng(a.seed)
    tmp = tempfile.mkdtemp(prefix="autoedit_")
    try:
        infos = [probe(c) for c in a.clips]
        sources = [Source(c, i, a.fit) for c, i in zip(a.clips, infos)]
        voice_path = a.voice or a.clips[0]
        print("1/5 analysing speech…")
        x16 = load_audio(voice_path, 16000)
        x48 = load_audio(voice_path, SR)
        segs = [(0.0, len(x16) / 16000)] if a.no_cut else speech_segments(x16)
        if not segs:
            raise SystemExit("No speech found in " + voice_path)
        aligned = None
        if a.script and not a.no_captions and not a.no_align:
            print("    aligning script to speech…")
            try:
                txt = open(a.script, encoding="utf-8").read()
                if os.path.exists(os.path.join(MODELS, PARAKEET, "tokens.txt")):
                    segs, aligned = word_align(txt, x16, segs)
                else:
                    segs, aligned = align_script(txt, segs, x16, a.lang)
            except Exception as e:
                print("    (alignment failed, using proportional captions:", e, ")")
        cut_audio, tmap = stitch(x48, segs)
        T = len(cut_audio) / SR
        removed = len(x16) / 16000 - T
        print(f"    {len(segs)} speech parts, removed {removed:.1f}s of pauses → {T:.1f}s")

        words = []
        if not a.no_captions:
            print("2/5 captions…")
            if aligned is not None:
                words = aligned
            elif a.script:
                words = script_words(open(a.script, encoding="utf-8").read(), segs)
            else:
                words = transcribe(x16, segs, a.lang)
            words = remap(words, tmap)
        print("3/5 planning shots…")
        if not a.voice:
            shots = plan_talk(tmap)
        elif a.plan and words:
            plan = json.load(open(a.plan)) if os.path.exists(a.plan) else json.loads(a.plan)
            ranges = sentence_ranges(words, T)
            if len(plan) != len(ranges):
                print(f"    plan has {len(plan)} entries, script has {len(ranges)} sentences — extra/missing reuse the last")
                plan = (plan + [plan[-1]] * len(ranges))[:len(ranges)]
            shots = plan_sentences(ranges, plan, sources, rng)
        else:
            shots = plan_broll(T, sources, tmap, rng)

        print("4/5 rendering video…")
        font = find_font(a.font)
        caps = Captions(words, font) if words else None
        hook = hook_overlay(a.hook, font) if a.hook else None
        vpath = os.path.join(tmp, "v.mp4")
        enc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
                                "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264",
                                "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p", vpath],
                               stdin=subprocess.PIPE)
        total = int(round(T * FPS))
        fidx = 0
        for sh in shots:
            n = max(1, int(round((sh["t"] + sh["d"]) * FPS)) - fidx)
            if fidx + n > total:
                n = total - fidx
            if n <= 0:
                continue
            for k, img in enumerate(sources[sh["src"]].frames(sh["s"], n)):
                u = k / max(1, n - 1)
                e = u * u * (3 - 2 * u)
                z = sh["z0"] + (sh["z1"] - sh["z0"]) * e
                fr = zoom_frame(img, z / sources[sh["src"]].hr)
                t = (fidx + k) / FPS
                if caps:
                    st = caps.state(t)
                    if st:
                        alpha_blit(fr, caps.render(*st), caps.y - 200)
                if hook is not None and t < a.hook_seconds:
                    alpha_blit(fr, hook, int(H * 0.16))
                if a.progress_bar:
                    fr[0:10, : int(W * t / T)] = (10, 214, 255)
                enc.stdin.write(fr.tobytes())
            fidx += n
        enc.stdin.close(); enc.wait()

        print("5/5 audio + mux…")
        vw = os.path.join(tmp, "voice.wav"); sf.write(vw, cut_audio, SR)
        aw = os.path.join(tmp, "a.wav"); master(vw, a.music, aw, T)
        run(["ffmpeg", "-y", "-v", "error", "-i", vpath, "-i", aw, "-map", "0:v", "-map", "1:a",
             "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", a.out + ".tmp.mp4"])
        os.replace(a.out + ".tmp.mp4", a.out)
        print(f"done → {a.out}  ({T:.1f}s)")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
