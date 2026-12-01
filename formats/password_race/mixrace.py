import json, sys, subprocess, numpy as np, soundfile as sf
sys.path.insert(0, "/home/claude/short"); from mix import sfx, SR
dur = float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",sys.argv[1]]))
voice = np.zeros(int((dur+1)*SR)); fx = np.zeros_like(voice)
def place(buf, x, t):
    s = int(t*SR); e = min(len(buf), s+len(x)); buf[s:e] += x[:e-s]
for m in json.load(open("marks.json")):
    if m["type"] == "voice":
        v, sr = sf.read(f"{m['key']}.wav"); place(voice, v/np.abs(v).max()*0.85, m["t"])
    else:
        kw = {k: v for k, v in m.items() if k not in ("type","kind","t")}
        place(fx, sfx(m["kind"], **kw)*1.3, m["t"])
env = np.convolve(np.abs(voice), np.ones(2400)/2400, mode="same")
mix = np.tanh((voice + fx*(1-0.4*np.clip(env/0.08,0,1)))*1.1)*0.95
sf.write("mix.wav", mix[:int(dur*SR)], SR)
