"""Close-up stills of the hands and feet of an animated clip, for reviewing wrists, palms
and shoes.

    blender -b -P render_closeup.py -- ANIM.glb OUT.png FRAME [FRAME ...]

One row per frame: left hand, right hand, left foot, right foot (400x400 each). The
camera sits on the outer side of each part, a little in front and above, and clips away
whatever lies between it and the part (the body would hide the feet in floor work).
"""

import math
import os
import sys

import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
SRC, OUT, FRAMES = argv[0], argv[1], [int(f) for f in argv[2:]]
LAB = os.path.expanduser(os.environ.get("ASSETFURNACE_DIR", "~/tools/image-to-3dlab"))
sys.path.insert(0, os.path.join(LAB, "scripts"))
import kimodo_retarget as kr  # noqa: E402
import numpy as np  # noqa: E402

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.scene.render.fps = 30
bpy.ops.import_scene.gltf(filepath=SRC)
for o in list(bpy.data.objects):
    if o.type == "MESH" and o.name.startswith("Icosphere"):
        bpy.data.objects.remove(o, do_unlink=True)
scene = bpy.context.scene
arm = next(o for o in scene.objects if o.type == "ARMATURE")
bones = arm.data.bones
parents = {b.name: (b.parent.name if b.parent else None) for b in bones}
heads = {b.name: np.array(b.head_local) for b in bones}
up = np.array(arm.matrix_world.to_3x3().normalized()).T @ np.array([0.0, 0.0, 1.0])
mapping, _ = kr.map_skintokens_to_soma(parents, heads, up)
inv = {}
for b, s in mapping.items():
    inv.setdefault(s, b)
targets = [("LeftHand", "LeftHandMiddle2"), ("RightHand", "RightHandMiddle2"),
           ("LeftFoot", "LeftToeBase"), ("RightFoot", "RightToeBase")]

world = bpy.data.worlds.new("w")
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.75, 0.76, 0.78, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 0.8
bpy.ops.object.camera_add()
cam = bpy.context.object
cam.data.lens = 60
scene.camera = cam
scene.render.engine = "BLENDER_EEVEE"
scene.render.resolution_x = scene.render.resolution_y = 400
scene.view_settings.view_transform = "Standard"
scene.render.image_settings.file_format = "PNG"

tiles = []
tmp = OUT + ".tiles"
os.makedirs(tmp, exist_ok=True)
for f in FRAMES:
    scene.frame_set(f)
    for a, b in targets:
        pa = arm.matrix_world @ arm.pose.bones[inv[a]].head
        pb = arm.matrix_world @ arm.pose.bones[inv[b]].head
        aim = (pa + pb) / 2
        size = max((pb - pa).length * 3.0, 0.12)
        # Look from the outer side of the limb (the character's left is +X after import),
        # a little from the front and above, and clip away anything nearer than the part.
        side = 1.0 if a.startswith("Left") else -1.0
        dist = size * 3.2
        loc = aim + Vector((side, -0.45, 0.55)).normalized() * dist
        cam.location = loc
        cam.data.clip_start = max(dist - size * 1.3, 0.01)
        cam.rotation_euler = (aim - loc).to_track_quat("-Z", "Y").to_euler()
        path = os.path.join(tmp, f"f{f}_{a}.png")
        scene.render.filepath = path
        bpy.ops.render.render(write_still=True)
        tiles.append(path)

# Stitch with Blender's image API (no PIL in Blender's Python).
cols, rows = 4, len(FRAMES)
sheet = bpy.data.images.new("sheet", width=400 * cols, height=400 * rows)
px = np.zeros((400 * rows, 400 * cols, 4), dtype=np.float32)
for i, path in enumerate(tiles):
    img = bpy.data.images.load(path)
    a = np.array(img.pixels[:], dtype=np.float32).reshape(400, 400, 4)
    r, c = divmod(i, cols)
    px[(rows - 1 - r) * 400:(rows - r) * 400, c * 400:(c + 1) * 400] = a
sheet.pixels = px.ravel()
sheet.filepath_raw = OUT
sheet.file_format = "PNG"
sheet.save()
print("CLOSEUP", OUT)
