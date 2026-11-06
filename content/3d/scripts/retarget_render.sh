#!/bin/bash
# Put a SOMA-77 motion on the rigged character, fix the palms, render a loop clip.
#
#   retarget_render.sh RIGGED.glb MOTION.npz OUT_DIR [--stand] [--roll DEG]
#
# --stand  camera for upright exercises (front, 35 degrees off); default is floor work
# --roll   hand roll in degrees (default 180, right for character/character_rigged.glb)
#
# Writes OUT_DIR/clip.mp4 (960x540, 30 fps, H.264, no audio), OUT_DIR/contact_sheet.png
# and the intermediate GLBs and frames. Needs AssetFurnace with SkinTokens installed
# (ASSETFURNACE_DIR, default ~/tools/image-to-3dlab), Blender 4.2+ and ffmpeg on PATH.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
LAB="${ASSETFURNACE_DIR:-$HOME/tools/image-to-3dlab}"
ST_PY="$LAB/vendor/SkinTokens/.venv/bin/python"
RIG="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
MOTION="$(cd "$(dirname "$2")" && pwd)/$(basename "$2")"
OUT="$3"; shift 3
VIEW=""; ROLL=180
while [ $# -gt 0 ]; do
  case "$1" in
    --stand) VIEW="--stand"; shift ;;
    --roll) ROLL="$2"; shift 2 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
done
mkdir -p "$OUT"; OUT="$(cd "$OUT" && pwd)"
rm -rf "$OUT/frames_render"
(cd "$LAB" && "$ST_PY" scripts/kimodo_retarget.py --rig "$RIG" --motion "$MOTION" --out "$OUT/anim.glb") > "$OUT/retarget.log" 2>&1
GLB="$OUT/anim.glb"
if [ "$ROLL" != "0" ]; then
  ASSETFURNACE_DIR="$LAB" "$ST_PY" "$HERE/twist_hands.py" "$GLB" "$OUT/anim_hands.glb" "$ROLL" >> "$OUT/retarget.log" 2>&1
  GLB="$OUT/anim_hands.glb"
fi
blender -b -P "$HERE/render_clip.py" -- "$GLB" "$OUT/frames_render" $VIEW > "$OUT/render.log" 2>&1
ffmpeg -y -loglevel error -framerate 30 -start_number 2 -i "$OUT/frames_render/frames/f_%04d.png" \
  -c:v libx264 -pix_fmt yuv420p -crf 23 -preset slow -movflags +faststart "$OUT/clip.mp4"
"$LAB/.venv/bin/python" - "$OUT" <<'EOF'
import glob
import sys
from PIL import Image
out = sys.argv[1]
frames = sorted(glob.glob(f"{out}/frames_render/frames/f_*.png"))
pick = [frames[round(i * (len(frames) - 1) / 7)] for i in range(8)]
ims = [Image.open(p).resize((480, 270)) for p in pick]
sheet = Image.new("RGB", (480 * 4, 270 * 2))
for i, im in enumerate(ims):
    sheet.paste(im, ((i % 4) * 480, (i // 4) * 270))
sheet.save(f"{out}/contact_sheet.png")
EOF
echo "$OUT/clip.mp4 $(ffprobe -v error -show_entries format=duration -of csv=p=0 "$OUT/clip.mp4")s"
