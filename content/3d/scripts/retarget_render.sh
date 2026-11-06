#!/bin/bash
# Put a SOMA-77 motion on the rigged character (scripts/retarget.py), render a loop clip.
#
#   retarget_render.sh RIGGED.glb MOTION.npz OUT_DIR [--stand | --side | --stand-side] [--roll DEG]
#
# --stand  camera for upright exercises (front, 35 degrees off); default is floor work
# --side   floor work seen straight from the character's left, nearly level (holds like the plank)
# --stand-side  upright work from 70 degrees off the front (lunges, step-ups: legs front and back)
# --cam    extra camera arguments for render_clip.py ("--floor-yaw 0 --floor-elev 25")
# --props  JSON list of props (a wall, a chair; see props.py)
# --roll   extra hand-only roll in degrees (default 0; retarget.py already fixes the arm roll)
#
# Writes OUT_DIR/clip.mp4 (portrait 540x960, 30 fps, H.264, no audio, plain background
# BG_COLOR, default E3E4E6), OUT_DIR/contact_sheet.png
# and the intermediate GLBs and frames. Needs AssetFurnace with SkinTokens installed
# (ASSETFURNACE_DIR, default ~/tools/image-to-3dlab), Blender 4.2+ and ffmpeg on PATH.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
LAB="${ASSETFURNACE_DIR:-$HOME/tools/image-to-3dlab}"
ST_PY="$LAB/vendor/SkinTokens/.venv/bin/python"
RIG="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
MOTION="$(cd "$(dirname "$2")" && pwd)/$(basename "$2")"
OUT="$3"; shift 3
VIEW=""; PROPS=""; ROLL=0; BG="${BG_COLOR:-E3E4E6}"
while [ $# -gt 0 ]; do
  case "$1" in
    --stand) VIEW="--stand"; shift ;;
    --side) VIEW="--floor-yaw 0 --floor-elev 5"; shift ;;
    --stand-side) VIEW="--stand --stand-yaw 70"; shift ;;
    --roll) ROLL="$2"; shift 2 ;;
    --props) PROPS="$2"; shift 2 ;;
    --cam) VIEW="$VIEW $2"; shift 2 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
done
mkdir -p "$OUT"; OUT="$(cd "$OUT" && pwd)"
rm -rf "$OUT/frames_render"
ASSETFURNACE_DIR="$LAB" "$ST_PY" "$HERE/retarget.py" "$RIG" "$MOTION" "$OUT/anim.glb" > "$OUT/retarget.log" 2>&1
GLB="$OUT/anim.glb"
if [ "$ROLL" != "0" ]; then
  ASSETFURNACE_DIR="$LAB" "$ST_PY" "$HERE/twist_hands.py" "$GLB" "$OUT/anim_hands.glb" "$ROLL" >> "$OUT/retarget.log" 2>&1
  GLB="$OUT/anim_hands.glb"
fi
PROP_ARGS=()
if [ -n "$PROPS" ]; then PROP_ARGS=(--props "$PROPS"); fi
blender -b -P "$HERE/render_clip.py" -- "$GLB" "$OUT/frames_render" $VIEW "${PROP_ARGS[@]+"${PROP_ARGS[@]}"}" > "$OUT/render.log" 2>&1
# Lay the transparent frames (character + shadow) on one flat colour.
SIZE="$(python3 -c "import struct,sys;d=open(sys.argv[1],'rb').read(24);print('%dx%d'%struct.unpack('>II',d[16:24]))" "$OUT/frames_render/still.png")"
ffmpeg -y -loglevel error -f lavfi -i "color=c=0x$BG:s=$SIZE:r=30" \
  -framerate 30 -start_number 2 -i "$OUT/frames_render/frames/f_%04d.png" \
  -filter_complex "[0][1]overlay=shortest=1,format=yuv420p" \
  -c:v libx264 -crf 23 -preset slow -movflags +faststart "$OUT/clip.mp4"
"$LAB/.venv/bin/python" - "$OUT" "$BG" <<'EOF'
import glob
import sys
from PIL import Image
out, bg = sys.argv[1], "#" + sys.argv[2]
frames = sorted(glob.glob(f"{out}/frames_render/frames/f_*.png"))


def on_bg(path):
    im = Image.open(path).convert("RGBA")
    base = Image.new("RGBA", im.size, bg)
    return Image.alpha_composite(base, im).convert("RGB")


pick = [frames[round(i * (len(frames) - 1) / 7)] for i in range(8)]
ims = [on_bg(p) for p in pick]
w, h = ims[0].width // 2, ims[0].height // 2
sheet = Image.new("RGB", (w * 8, h))
for i, im in enumerate(ims):
    sheet.paste(im.resize((w, h)), (i * w, 0))
sheet.save(f"{out}/contact_sheet.png")
EOF
echo "$OUT/clip.mp4 $(ffprobe -v error -show_entries format=duration -of csv=p=0 "$OUT/clip.mp4")s"
