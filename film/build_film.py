"""Assemble the PRECOG demo film: real frames, generated narration, small captions.

Inputs
    film/frames/*.png    static cards and the repository screenshot, 1600x900
    film/cap/*.png       a frame sequence captured from the live app, one state
                         per word, painted by web/static/app.js in capture mode
    film/vo/*.ogg        narration, one clip per beat

Output
    film/precog-demo.mp4 1600x900, 25 fps, AAC stereo, captions burned in

Every segment's video length is derived from its own narration clip, so the
audio and the picture cannot drift apart.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FRAMES = ROOT / "frames"
CAP = ROOT / "cap"
VO = ROOT / "vo"
OUT = ROOT / "build"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

# (stills, gap after the narration, caption)
SEGMENTS = [
    ([CAP / "f006.png"], 0.35, "shopping agents wait. salespeople do not."),
    ([FRAMES / "s1.png"], 0.35, "one word at a time - every candidate kept"),
    (None, 0.30, "1074 products then one"),                     # full capture sequence
    ([FRAMES / "s4.png"], 0.45, "commit only when one product is left"),
    ([CAP / f"f{n:03d}.png" for n in (20, 22, 24, 26, 28, 31)], 0.35,
     "the order is pre-built and reversible"),
    ([FRAMES / "s5.png"], 0.40, "97% accurate - 12 us per word - 0 model calls"),
    ([FRAMES / "repo.png"], 0.35, "35 tests - python 3.9 to 3.12 - no dependencies"),
    ([FRAMES / "s8.png"], 0.90, "the order exists before the sentence does"),
]


def dur(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True).stdout
    return float(out.strip())


def esc(text: str) -> str:
    return (text.replace("\\", r"\\\\").replace(":", r"\:")
                .replace("'", r"\'").replace(",", r"\,").replace("%", r"\%"))


def caption(text: str) -> str:
    return (f"drawtext=fontfile={FONT}:text='{esc(text)}':"
            "fontcolor=white@0.93:fontsize=27:"
            "box=1:boxcolor=0x080a0e@0.66:boxborderw=14:"
            "x=(w-text_w)/2:y=h-58")


def build_segment(i: int, stills, gap: float, text: str) -> float:
    vo = VO / f"{i:02d}.ogg"
    total = round(dur(vo) + gap, 3)
    clip = OUT / f"v{i}.mp4"
    wav = OUT / f"a{i}.wav"

    if stills is None:                       # the live capture sequence
        frames = sorted(CAP.glob("f*.png"))
        per = total / len(frames)
        lst = OUT / "cap.txt"
        lst.write_text("".join(f"file '{p}'\nduration {per:.4f}\n" for p in frames)
                       + f"file '{frames[-1]}'\n")
        src = ["-f", "concat", "-safe", "0", "-i", str(lst)]
    elif len(stills) == 1:
        src = ["-loop", "1", "-i", str(stills[0])]
    else:
        per = total / len(stills)
        lst = OUT / f"seg{i}.txt"
        lst.write_text("".join(f"file '{p}'\nduration {per:.4f}\n" for p in stills)
                       + f"file '{stills[-1]}'\n")
        src = ["-f", "concat", "-safe", "0", "-i", str(lst)]

    # app frames are matted to 1440x810 so the caption band never covers the UI
    matte = stills is None or (stills and stills[0].parent.name == "cap")
    geo = ("scale=1440:810,pad=1600:900:(ow-iw)/2:(oh-ih)/2:color=0x06070a"
           if matte else "scale=1600:900:force_original_aspect_ratio=decrease,"
                         "pad=1600:900:(ow-iw)/2:(oh-ih)/2:color=0x06070a")
    vf = (f"fps=25,{geo},{caption(text)},"
          "fade=t=in:st=0:d=0.35,format=yuv420p")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *src, "-t", str(total),
                    "-vf", vf, "-r", "25", "-c:v", "libx264", "-crf", "19",
                    "-preset", "medium", "-pix_fmt", "yuv420p", str(clip)], check=True)

    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(vo),
                    "-af", f"apad=whole_dur={total},atrim=0:{total},"
                           "loudnorm=I=-16:TP=-1.5:LRA=11",
                    "-ar", "48000", "-ac", "2", str(wav)], check=True)
    print(f"  seg {i}: {total:5.2f}s  {text}")
    return total


def main() -> None:
    OUT.mkdir(exist_ok=True)
    for f in OUT.glob("*"):
        f.unlink()
    (ROOT / "film.json").write_text(json.dumps(
        [{"index": i, "caption": s[2]} for i, s in enumerate(SEGMENTS, 1)], indent=1))

    total = 0.0
    for i, (stills, gap, text) in enumerate(SEGMENTS, 1):
        total += build_segment(i, stills, gap, text)

    vlist = OUT / "v.txt"
    vlist.write_text("".join(f"file 'v{i}.mp4'\n" for i in range(1, len(SEGMENTS) + 1)))
    alist = OUT / "a.txt"
    alist.write_text("".join(f"file 'a{i}.wav'\n" for i in range(1, len(SEGMENTS) + 1)))

    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                    "-i", str(vlist), "-c", "copy", str(OUT / "video.mp4")], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                    "-i", str(alist), "-c", "copy", str(OUT / "audio.wav")], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error",
                    "-i", str(OUT / "video.mp4"), "-i", str(OUT / "audio.wav"),
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest",
                    "-movflags", "+faststart", str(ROOT / "precog-demo.mp4")], check=True)

    final = dur(ROOT / "precog-demo.mp4")
    size = (ROOT / "precog-demo.mp4").stat().st_size / 1e6
    print(f"\nprecog-demo.mp4  {final:.1f}s  {size:.1f} MB  (planned {total:.1f}s)")


if __name__ == "__main__":
    main()
