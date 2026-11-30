#!/bin/sh
# usage: build.sh ru|en
set -e
cd /home/claude/short
LANG_=$1
export SHORT_LANG=$LANG_
MD=media_$LANG_
printf "S1Hook\nS2Brute\nS3Growth\nS4Dict\nS5Defend\n" | \
  xargs -P 2 -I{} sh -c "manim render -q h --disable_caching --media_dir $MD short.py {} > /tmp/r_${LANG_}_{}.log 2>&1 || { echo FAIL {}; tail -20 /tmp/r_${LANG_}_{}.log; }"
VD=$MD/videos/short/1920p30
: > list_$LANG_.txt
for s in S1Hook S2Brute S3Growth S4Dict S5Defend; do echo "file '$VD/$s.mp4'" >> list_$LANG_.txt; done
ffmpeg -y -v error -f concat -safe 0 -i list_$LANG_.txt -c copy video_$LANG_.tmp.mp4
python3 mix.py $LANG_ $VD
ffmpeg -y -v error -i video_$LANG_.tmp.mp4 -i mix_$LANG_.wav -map 0:v -map 1:a -c:v copy -c:a aac -b:a 192k -shortest short_$LANG_.tmp.mp4
mv short_$LANG_.tmp.mp4 short_$LANG_.mp4
rm video_$LANG_.tmp.mp4
ffprobe -v error -show_entries format=duration -of csv=p=0 short_$LANG_.mp4
