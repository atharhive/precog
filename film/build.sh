#!/usr/bin/env bash
# Assemble the demo film. Card scenes get a slow push-in; live app frames are
# left pixel-exact, because a 6% zoom crops the UI chrome that carries meaning.
set -euo pipefail
cd "$(dirname "$0")"
F=frames; O=clips; mkdir -p $O
scenes=(s1 live-mid live-end s2 s3 s4 s5 s6 s7 s8)
durs=(8      13       12        12 13 12 12 9  12 8)
zooms=(1     0        0         1  1  1  1  1  1  1)
: > $O/list.txt
for i in "${!scenes[@]}"; do
  n=$((i+1)); d=${durs[$i]}; src="$F/${scenes[$i]}.png"; out="$O/c$n.mp4"
  if [ "${zooms[$i]}" = "1" ]; then
    VF="scale=1760:990,zoompan=z='min(1.0+0.00035*in,1.06)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s=1600x900:fps=25,fade=t=in:st=0:d=0.45,format=yuv420p"
  else
    VF="scale=1600:900,fade=t=in:st=0:d=0.35,format=yuv420p"
  fi
  ffmpeg -y -loglevel error -loop 1 -i "$src" -t "$d" -vf "$VF" \
    -c:v libx264 -crf 20 -preset veryfast -pix_fmt yuv420p "$out"
  echo "file 'c$n.mp4'" >> $O/list.txt
done
ffmpeg -y -loglevel error -f concat -safe 0 -i $O/list.txt -c copy precog-demo.mp4
ffprobe -v error -show_entries format=duration,size -of default=nw=1 precog-demo.mp4
