"""Make the clips listed in clips.json: motion -> retarget -> render -> mp4 + poster.

    python scripts/make_clips.py [exercise-id ...]     (run from content/3d/)

Writes out/clips/<id>.mp4 (portrait 540x960) and out/clips/<id>.jpg (the poster frame at `posterAt`, a
fraction of the loop), plus <id>-mirror.mp4/.jpg for clips marked "mirror", and keeps the per-clip work files in out/work/<id>/. With no ids,
makes every clip in the manifest.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out"
manifest = json.loads((ROOT / "clips.json").read_text())
wanted = set(sys.argv[1:])
clips = [c for c in manifest["clips"] if not wanted or c["exercise"] in wanted]
missing = wanted - {c["exercise"] for c in manifest["clips"]}
if missing:
    sys.exit(f"not in clips.json: {', '.join(sorted(missing))}")

tpose = OUT / "soma_tpose.npy"
if not tpose.exists():
    subprocess.run([sys.executable, str(ROOT / "scripts/make_soma_tpose.py"), str(tpose)], check=True)
(OUT / "motion").mkdir(parents=True, exist_ok=True)
(OUT / "clips").mkdir(parents=True, exist_ok=True)

for c in clips:
    cid = c["exercise"]
    motion = OUT / "motion" / f"{cid}.npz"
    print(f"== {cid}")
    subprocess.run([sys.executable, str(ROOT / c["motion"]), str(tpose), str(motion), *c.get("motionArgs", [])],
                   check=True)
    work = OUT / "work" / cid
    cmd = [str(ROOT / "scripts/retarget_render.sh"), str(ROOT / manifest["character"]), str(motion), str(work),
           "--roll", str(c.get("handRollDegrees", manifest["handRollDegrees"]))]
    if c["view"] in ("stand", "side", "stand-side"):
        cmd.append(f"--{c['view']}")
    if c.get("camera"):
        cmd += ["--cam", " ".join(c["camera"])]  # per-clip camera tweak on top of the view
    if c.get("props"):
        cmd += ["--props", json.dumps(c["props"])]
    subprocess.run(cmd, check=True)
    clip = OUT / "clips" / f"{cid}.mp4"
    clip.write_bytes((work / "clip.mp4").read_bytes())
    frames = sorted((work / "frames_render" / "frames").glob("f_*.png"))
    poster = frames[min(len(frames) - 1, round(c.get("posterAt", 0.0) * (len(frames) - 1)))]
    bg = os.environ.get("BG_COLOR", "E3E4E6")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"color=c=0x{bg}:s=16x16",
                    "-i", str(poster), "-filter_complex", "[0][1]scale2ref[b][f];[b][f]overlay",
                    "-frames:v", "1", "-q:v", "3", str(OUT / "clips" / f"{cid}.jpg")], check=True)
    size = clip.stat().st_size // 1024
    print(f"   {clip.relative_to(ROOT)} ({size} KB), poster {poster.name}")
    if c.get("mirror"):
        # One-sided exercise: the other side is the same clip mirrored left-right.
        for src, dst in ((clip, OUT / "clips" / f"{cid}-mirror.mp4"),
                         (OUT / "clips" / f"{cid}.jpg", OUT / "clips" / f"{cid}-mirror.jpg")):
            args = ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "23", "-preset", "slow",
                    "-movflags", "+faststart"] if src.suffix == ".mp4" else ["-q:v", "3"]
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-vf", "hflip", *args, str(dst)],
                           check=True)
        print(f"   + {cid}-mirror.mp4")
