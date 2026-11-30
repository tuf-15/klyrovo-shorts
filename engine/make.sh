#!/bin/sh
# usage: make.sh <video_id>   (run tts2.py first)
set -e
cd "$(dirname "$0")"
V=$1
mkdir -p build out
VID=$V manim render -q h --disable_caching --media_dir media/$V -o $V engine.py Video > build/$V.log 2>&1 || { echo "FAIL $V"; tail -20 build/$V.log; exit 1; }
SRC=$(find media/$V -name "$V.mp4" | head -1)
python3 mix2.py $V $SRC > /dev/null
ffmpeg -y -v error -i $SRC -i build/$V.wav -map 0:v -map 1:a -c:v copy \
  -af loudnorm=I=-14:TP=-1.5:LRA=11 -ar 48000 -c:a aac -b:a 192k out/$V.tmp.mp4
mv out/$V.tmp.mp4 out/$V.mp4
printf "%s %.1fs\n" $V $(ffprobe -v error -show_entries format=duration -of csv=p=0 out/$V.mp4)
