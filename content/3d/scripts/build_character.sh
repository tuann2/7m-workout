#!/bin/bash
# Build the rigged character from a front and a back picture.
#
#   build_character.sh FRONT.png BACK.png OUT_DIR
#
# Steps: silhouette check -> Pixal3D mesh from both pictures -> AssetFurnace Finish
# (Pixal3D clean-up to 50,000 faces, high detail, Pixel Match) -> SkinTokens rig ->
# skin-weight clean-up -> rig check. Writes OUT_DIR/character_rigged.glb plus logs and
# AssetFurnace's own provenance records. Needs AssetFurnace v0.5.7 with Pixal3D (front +
# back weights) and the auto-rigger installed (ASSETFURNACE_DIR, default
# ~/tools/image-to-3dlab), and Blender 4.2+.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
LAB="${ASSETFURNACE_DIR:-$HOME/tools/image-to-3dlab}"
abs() { echo "$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"; }
FRONT="$(abs "$1")"; BACK="$(abs "$2")"; OUT="$3"
mkdir -p "$OUT"; OUT="$(cd "$OUT" && pwd)"
export DO_NOT_TRACK=1 I3D_NO_USAGE=1 I3D_NO_NOTICES=1 HF_HUB_OFFLINE=1
PY="$LAB/.venv/bin/python"
ST_PY="$LAB/vendor/SkinTokens/.venv/bin/python"

echo "1/4 silhouette check"
ASSETFURNACE_DIR="$LAB" "$PY" "$HERE/check_front_back.py" "$FRONT" "$BACK" "$OUT/silhouette_overlay.png" | tee "$OUT/silhouette.txt"

echo "2/4 mesh from front + back (a few minutes)"
(cd "$LAB" && "$PY" scripts/pixal3d_generate.py "$FRONT" "$OUT/mesh_raw.glb" --seed 42 --back "$BACK") > "$OUT/generate.log" 2>&1

echo "3/4 finish"
(cd "$LAB" && "$PY" -u scripts/retopo_repaint.py "$OUT/mesh_raw.glb" "$FRONT" "$OUT/character.glb" \
  --views "$OUT/mesh_raw.svviews" --native-dump "$OUT/mesh_raw.post.bin" \
  --detail high --skip-paint --skip-compress) > "$OUT/finish.log" 2>&1

echo "4/4 rig"
read -r P1 P2 < <("$PY" -c "import socket;a=[socket.socket() for _ in range(2)];[x.bind(('127.0.0.1',0)) for x in a];print(*[x.getsockname()[1] for x in a])")
(cd "$LAB/vendor/SkinTokens" && SKINTOKENS_PORT=$P1 SKINTOKENS_BPY_PORT=$P2 "$ST_PY" demo.py \
  --input "$OUT/character.glb" --output "$OUT/character_rigged.glb" --use_transfer) > "$OUT/rig.log" 2>&1
(cd "$LAB" && "$ST_PY" scripts/clean_skin_weights.py --in "$OUT/character_rigged.glb" --out "$OUT/character_rigged.glb") >> "$OUT/rig.log" 2>&1
(cd "$LAB" && "$ST_PY" -c "import sys, json, pathlib; sys.path.insert(0, 'scripts'); import rig_check; print(json.dumps(rig_check.check(pathlib.Path(sys.argv[1])), indent=1))" "$OUT/character_rigged.glb") | tee "$OUT/rig_check.json"
shasum -a 256 "$OUT/character_rigged.glb"
