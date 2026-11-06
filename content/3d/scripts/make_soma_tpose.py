"""Write the SOMA-77 standard T-pose (joint positions, hips at the origin) as a .npy.

The motion scripts author poses relative to this T-pose. It is recovered from one of the
motion clips that ship with AssetFurnace (pre-made with NVIDIA Kimodo), so the file itself
is not kept in this repository.

    python make_soma_tpose.py OUT.npy
"""

import os
import sys
from pathlib import Path

LAB = os.path.expanduser(os.environ.get("ASSETFURNACE_DIR", "~/tools/image-to-3dlab"))
sys.path.insert(0, os.path.join(LAB, "scripts"))
import kimodo_retarget as kr  # noqa: E402
import numpy as np  # noqa: E402

g, joints0, _ = kr.load_motion(Path(LAB) / "image_to_3dlab" / "motions" / "idle.npz")
tpose = kr.soma_tpose(g, joints0[None])
np.save(sys.argv[1], tpose)
I = kr.SOMA_INDEX
print(f"wrote {sys.argv[1]}: hips-to-toe {tpose[I['Hips'], 1] - tpose[I['LeftToeBase'], 1]:.3f} m, "
      f"left hand x {tpose[I['LeftHand'], 0]:.3f} m")
