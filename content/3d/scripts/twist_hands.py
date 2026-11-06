"""Roll both hands about their own bone axis on every frame (fix palms that face the wrong way).

    <SkinTokens venv python> twist_hands.py IN.glb OUT.glb DEGREES_LEFT
The right hand gets the mirrored roll.
"""

import math
import os
import sys

import bpy
import numpy as np
from mathutils import Quaternion

LAB = os.path.expanduser(os.environ.get("ASSETFURNACE_DIR", "~/tools/image-to-3dlab"))
sys.path.insert(0, os.path.join(LAB, "scripts"))
import kimodo_retarget as kr  # noqa: E402

src, dst, deg = sys.argv[1], sys.argv[2], float(sys.argv[3])
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.scene.render.fps = 30
bpy.ops.import_scene.gltf(filepath=src)
arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
bones = arm.data.bones
parents = {b.name: (b.parent.name if b.parent else None) for b in bones}
heads = {b.name: np.array(b.head_local) for b in bones}
up = np.array(arm.matrix_world.to_3x3().normalized()).T @ np.array([0.0, 0, 1])
mapping, _ = kr.map_skintokens_to_soma(parents, heads, up)
hands = {mapping_name: b for b, mapping_name in mapping.items() if mapping_name in ("LeftHand", "RightHand")}
print("hands:", hands)

act = arm.animation_data.action
f0, f1 = (int(x) for x in act.frame_range)
roll = {"LeftHand": Quaternion((0, 1, 0), math.radians(deg)),
        "RightHand": Quaternion((0, 1, 0), math.radians(-deg))}
keys = {}
for f in range(f0, f1 + 1):
    bpy.context.scene.frame_set(f)
    for side, b in hands.items():
        pb = arm.pose.bones[b]
        keys[(f, b)] = pb.rotation_quaternion.copy() @ roll[side]
for (f, b), q in keys.items():
    pb = arm.pose.bones[b]
    pb.rotation_quaternion = q
    pb.keyframe_insert("rotation_quaternion", frame=f)
for o in list(bpy.data.objects):
    if o.type == "MESH" and o.name.startswith("Icosphere"):
        bpy.data.objects.remove(o, do_unlink=True)
bpy.ops.export_scene.gltf(filepath=dst, export_format="GLB", export_animations=True)
print("done", f0, f1)
