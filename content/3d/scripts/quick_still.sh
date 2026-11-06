#!/bin/bash
# Retarget a motion and render single frames, for checking a pose before the full clip.
#   quick_still.sh MOTION.npz OUT_DIR "FRAME FRAME ..." [render_clip view args...]
# Writes OUT_DIR/f<frame>.png on the clip background, and OUT_DIR/anim.glb.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
LAB="${ASSETFURNACE_DIR:-$HOME/tools/image-to-3dlab}"
MOTION="$1"; OUT="$2"; FRAMES="$3"; shift 3
mkdir -p "$OUT"
"$LAB/vendor/SkinTokens/.venv/bin/python" "$HERE/retarget.py" "$HERE/../character/character_rigged.glb" "$MOTION" "$OUT/anim.glb" > "$OUT/retarget.log" 2>&1
for f in $FRAMES; do
  blender -b -P "$HERE/render_clip.py" -- "$OUT/anim.glb" "$OUT/r$f" --first "$f" --last "$f" --still-only "$@" > "$OUT/render_$f.log" 2>&1
  "$LAB/.venv/bin/python" -c "
from PIL import Image; import sys
a = Image.open(sys.argv[1]).convert('RGBA'); b = Image.new('RGB', a.size, (227, 228, 230)); b.paste(a, (0, 0), a); b.save(sys.argv[2])" "$OUT/r$f/still.png" "$OUT/f$f.png"
done
grep -E "grounded|levelled|declared" "$OUT/retarget.log" || true
