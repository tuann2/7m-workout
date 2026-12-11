"""Check a front + back pair the way Pixal3D will read it.

Cuts both out with the tool's own matte, frames each with the tool's own pad_view (subject
centred, longer side at 90%), flips the back left-right, and compares the silhouettes.

    <lab .venv python> check_front_back.py FRONT.png BACK.png OUT_overlay.png

Prints the overlap (IoU) overall and per height band, so a mismatch can be located.
"""

import os
import sys

LAB = os.path.expanduser(os.environ.get("ASSETFURNACE_DIR", "~/tools/image-to-3dlab"))
sys.path[:0] = [LAB, os.path.join(LAB, "scripts")]

import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

import pixal3d_generate as pg  # noqa: E402
from image_to_3dlab import matte  # noqa: E402


def framed_mask(path):
    with Image.open(path) as im:
        cut = im.convert("RGBA") if matte.is_matted(im) else matte.cut_out(im.convert("RGB"))[0]
    view = pg.pad_view(cut, pg.VIEW_SIZE)
    return np.array(view.getchannel("A")) > 128, view


front, front_view = framed_mask(sys.argv[1])
back, back_view = framed_mask(sys.argv[2])
back = back[:, ::-1]  # seen from behind, left and right swap


def iou(a, b):
    union = (a | b).sum()
    return (a & b).sum() / union if union else 1.0


print(f"overall silhouette IoU: {iou(front, back):.3f}  (good >= 0.90, check < 0.85)")
rows = np.where(front.any(1) | back.any(1))[0]
top, bottom = rows.min(), rows.max()
bands = ["head", "shoulders/chest", "waist/hands", "thighs", "knees/shins", "feet"]
edges = np.linspace(top, bottom + 1, len(bands) + 1).astype(int)
for name, a, b in zip(bands, edges[:-1], edges[1:]):
    print(f"  {name:16s} IoU {iou(front[a:b], back[a:b]):.3f}")
fh = np.where(front.any(1))[0]
bh = np.where(back.any(1))[0]
print(f"subject height in frame: front {fh.max() - fh.min()} px, back {bh.max() - bh.min()} px")

overlay = np.zeros(front.shape + (3,), np.uint8) + 255
overlay[front & ~back] = (220, 60, 60)    # only in front: red
overlay[back & ~front] = (60, 90, 220)    # only in back: blue
overlay[front & back] = (150, 150, 150)   # both: grey
Image.fromarray(overlay).save(sys.argv[3])
print("overlay:", sys.argv[3], "(grey = match, red = front only, blue = back only)")
