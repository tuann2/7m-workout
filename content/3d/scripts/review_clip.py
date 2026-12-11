"""Gather the review material decision 0006 asks for, for clips made by make_clips.py.

    python scripts/review_clip.py [exercise-id ...]     (run from content/3d/, AssetFurnace's Python)

Per clip, in out/review/<id>/:
  compare.png   J&J reference (top) and the clip (bottom), six frames at equal loop fractions
  closeup.png   hands and feet up close at the start, 1/4, 1/2 and 3/4 of the loop
  contact.txt   heel and toe height of each shoe above the floor at the same frames
  metrics.txt   form measurements of the reference and of the clip's motion
  report.md     the above in one page, with the checks to tick

The J&J material stays outside the repository: JJ_VIDEOS (default
~/tools/jj-ref/apk/assets/full_res_videos) holds the extracted reference videos, JJ_POSES
(default ~/tools/jj-ref) their pose files (made with extract_pose.py when missing, using
MEDIAPIPE_PYTHON, default ~/tools/mediapipe/.venv/bin/python).
"""

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out"
JJ_VIDEOS = Path(os.path.expanduser(os.environ.get("JJ_VIDEOS", "~/tools/jj-ref/apk/assets/full_res_videos")))
JJ_POSES = Path(os.path.expanduser(os.environ.get("JJ_POSES", "~/tools/jj-ref")))
MP_PY = os.path.expanduser(os.environ.get("MEDIAPIPE_PYTHON", "~/tools/mediapipe/.venv/bin/python"))

manifest = json.loads((ROOT / "clips.json").read_text())
wanted = set(sys.argv[1:])
clips = [c for c in manifest["clips"] if not wanted or c["exercise"] in wanted]


def run(cmd, **kw):
    return subprocess.run(cmd, check=True, capture_output=True, text=True, **kw).stdout


for c in clips:
    cid = c["exercise"]
    clip = OUT / "clips" / f"{cid}.mp4"
    anim = OUT / "work" / cid / "anim.glb"
    if not clip.exists() or not anim.exists():
        print(f"{cid}: no clip yet, run make_clips.py first")
        continue
    rev = OUT / "review" / cid
    rev.mkdir(parents=True, exist_ok=True)
    frames = sorted((OUT / "work" / cid / "frames_render" / "frames").glob("f_*.png"))
    first, last = int(frames[0].stem[2:]), int(frames[-1].stem[2:])
    picks = [first + round((last - first) * q) for q in (0, 0.25, 0.5, 0.75)]

    ref = JJ_VIDEOS / c["reference"] if c.get("reference") else None
    rows = [f"3D={clip}"]
    if ref and ref.exists():
        rows.insert(0, f"J&J={ref}")
    run([sys.executable, str(ROOT / "scripts/compare_rows.py"), str(rev / "compare.png"), "6", *rows])

    run(["blender", "-b", "-P", str(ROOT / "scripts/render_closeup.py"), "--", str(anim),
         str(rev / "closeup.png"), *map(str, picks)])
    contact = run(["blender", "-b", "-P", str(ROOT / "scripts/shoe_contact.py"), "--", str(anim),
                   *map(str, picks)])
    contact = "\n".join(line for line in contact.splitlines() if line.startswith("frame"))
    (rev / "contact.txt").write_text(contact + "\n")

    metrics = ""
    kind = c.get("metrics")
    if kind:
        motion = OUT / "motion" / f"{cid}.npz"
        metrics += run([sys.executable, str(ROOT / "scripts/form_metrics.py"), kind, "soma", str(motion),
                        str(OUT / "soma_tpose.npy")])
        if ref and ref.exists():
            pose = JJ_POSES / f"meas_{ref.stem}.npz"
            if not pose.exists() and Path(MP_PY).exists():
                run([MP_PY, str(ROOT / "scripts/extract_pose.py"), str(ref), str(pose)])
            if pose.exists():
                metrics = run([sys.executable, str(ROOT / "scripts/form_metrics.py"), kind, "mp", str(pose)]) + metrics
    (rev / "metrics.txt").write_text(metrics)

    report = f"""# Review: {cid}

Clip: `out/clips/{cid}.mp4` ({clip.stat().st_size // 1024} KB), reference: {c.get('reference') or 'none'}

## 1. Technique against the reference
![compare](compare.png)

```
{metrics.strip() or 'no measurements for this exercise yet'}
```

## 2. Close-up, frames {', '.join(map(str, picks))}
Columns: left hand, right hand, left foot, right foot.

![closeup](closeup.png)

## 3. Shoe contact (rig units, mm above the floor)
```
{contact}
```

## Checks
- [ ] Technique matches the reference, or the differences are explained
- [ ] Wrists natural, palms facing the right way
- [ ] Shoes flat and on the floor while planted; nothing through the floor
- [ ] No torn or stretched mesh, no pinching at joints
- [ ] Owner approved
"""
    (rev / "report.md").write_text(report)
    print(f"{cid}: {rev.relative_to(ROOT)}/report.md")
