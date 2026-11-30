"""Contact sheet: last frame of every beat. python3 sheet.py <vid>"""
import json, subprocess, sys
from PIL import Image

vid = sys.argv[1]
marks = [m["t"] for m in json.load(open(f"timing/{vid}.json")) if m["type"] == "voice"]
dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                     "-of", "csv=p=0", f"out/{vid}.mp4"]))
ends = marks[1:] + [dur - 0.1]
ims = []
for t in ends:
    t = max(0, t - 0.3)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.2f}", "-i", f"out/{vid}.mp4", "-frames:v", "1",
                    "-vf", "scale=270:480", "/tmp/f.png"], check=True)
    ims.append(Image.open("/tmp/f.png").copy())
sheet = Image.new("RGB", (280 * len(ims), 480), "white")
for k, im in enumerate(ims):
    sheet.paste(im, (k * 280, 0))
sheet.save(f"build/{vid}_sheet.png")
