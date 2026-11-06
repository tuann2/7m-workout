"""Measure how each shoe meets the floor in an animated clip: the lowest heel point and the
lowest toe point above the clip's floor, per sampled frame.

    blender -b -P shoe_contact.py -- ANIM.glb FRAME [FRAME ...]

A flat, planted shoe has heel and toe both within a few millimetres of the floor. The
floor is the lowest mesh point over the frames given (as in render_clip.py).
"""

import os
import sys

import bpy
import numpy as np

argv = sys.argv[sys.argv.index("--") + 1:]
SRC, FRAMES = argv[0], [int(f) for f in argv[1:]]
LAB = os.path.expanduser(os.environ.get("ASSETFURNACE_DIR", "~/tools/image-to-3dlab"))
sys.path.insert(0, os.path.join(LAB, "scripts"))
import kimodo_retarget as kr  # noqa: E402

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.scene.render.fps = 30
bpy.ops.import_scene.gltf(filepath=SRC)
for o in list(bpy.data.objects):
    if o.type == "MESH" and o.name.startswith("Icosphere"):
        bpy.data.objects.remove(o, do_unlink=True)
scene = bpy.context.scene
arm = next(o for o in scene.objects if o.type == "ARMATURE")
mesh = next(o for o in scene.objects if o.type == "MESH")
bones = arm.data.bones
parents = {b.name: (b.parent.name if b.parent else None) for b in bones}
heads = {b.name: np.array(b.head_local) for b in bones}
up = np.array(arm.matrix_world.to_3x3().normalized()).T @ np.array([0.0, 0.0, 1.0])
mapping, _ = kr.map_skintokens_to_soma(parents, heads, up)
groups = {g.index: g.name for g in mesh.vertex_groups}
side_of = {}
for v in mesh.data.vertices:
    best = max(v.groups, key=lambda g: g.weight, default=None)
    if best is None:
        continue
    s = mapping.get(groups.get(best.group), "")
    for lr in ("Left", "Right"):
        if s in (f"{lr}Foot", f"{lr}ToeBase", f"{lr}ToeEnd"):
            side_of[v.index] = lr
idx = {lr: np.array([i for i, s in side_of.items() if s == lr]) for lr in ("Left", "Right")}

pts_by_frame = {}
for f in FRAMES:
    scene.frame_set(f)
    dg = bpy.context.evaluated_depsgraph_get()
    ev = mesh.evaluated_get(dg)
    me = ev.to_mesh()
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3) @ np.array(ev.matrix_world.to_3x3()).T + np.array(ev.matrix_world.translation)
    ev.to_mesh_clear()
    pts_by_frame[f] = co
floor = min(co[:, 2].min() for co in pts_by_frame.values())
for f, co in pts_by_frame.items():
    row = []
    for lr in ("Left", "Right"):
        p = co[idx[lr]]
        # Heel/toe split along the shoe's own long axis, projected on the floor plane.
        flat = p[:, :2] - p[:, :2].mean(0)
        axis = np.linalg.svd(flat, full_matrices=False)[2][0]
        s = flat @ axis
        # The toe end is the one farther from the ankle (higher points are the ankle).
        hi = p[:, 2] > np.percentile(p[:, 2], 80)
        if s[hi].mean() > 0:
            s = -s
        heel = p[s < np.percentile(s, 20), 2].min() - floor
        toe = p[s > np.percentile(s, 80), 2].min() - floor
        row.append(f"{lr} heel {heel * 1000:5.1f} mm toe {toe * 1000:5.1f} mm")
    print(f"frame {f:3d}: " + " | ".join(row))
