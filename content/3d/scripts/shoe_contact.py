"""Measure how each shoe meets the floor in an animated clip: the lowest heel point and the
lowest toe point above the clip's floor, per sampled frame.

    blender -b -P shoe_contact.py -- ANIM.glb FRAME [FRAME ...]

A flat, planted shoe has heel and toe both within a few millimetres of the floor. The
floor is the lowest mesh point over the clip (as in render_clip.py). 'low' is the shoe's
lowest point: a shoe on its toes has toe and low near 0 and the heel up.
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

inv = {}
for b, s_ in mapping.items():
    inv.setdefault(s_, b)
act = arm.animation_data.action
LAST = int(act.frame_range[1])


def mesh_points():
    dg = bpy.context.evaluated_depsgraph_get()
    ev = mesh.evaluated_get(dg)
    me = ev.to_mesh()
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3) @ np.array(ev.matrix_world.to_3x3()).T + np.array(ev.matrix_world.translation)
    ev.to_mesh_clear()
    return co


# The floor is the lowest mesh point over the rendered frames (2..last, every 2nd), as in
# render_clip.py; frame 1 is the T-pose.
floor = np.inf
for f in range(2, LAST + 1, 2):
    scene.frame_set(f)
    floor = min(floor, mesh_points()[:, 2].min())

# Label heel and toe vertices once, on frame 1 (the standing T-pose, feet flat), along the
# shoe's long axis on the floor plane. The labels follow the skinned vertices, so they stay
# right when the foot later stands on its toes.
scene.frame_set(1)
co = mesh_points()
part = {}
for lr in ("Left", "Right"):
    p = co[idx[lr]]
    flat = p[:, :2] - p[:, :2].mean(0)
    axis = np.linalg.svd(flat, full_matrices=False)[2][0]
    s = flat @ axis
    hi = p[:, 2] > np.percentile(p[:, 2], 80)  # the ankle end of the shoe is the heel end
    if s[hi].mean() > 0:
        s = -s
    part[lr] = (idx[lr][s < np.percentile(s, 20)], idx[lr][s > np.percentile(s, 80)])

for f in FRAMES:
    scene.frame_set(f)
    co = mesh_points()
    row = []
    for lr in ("Left", "Right"):
        heel_i, toe_i = part[lr]
        heel = co[heel_i, 2].min() - floor
        toe = co[toe_i, 2].min() - floor
        low = co[idx[lr], 2].min() - floor
        row.append(f"{lr} heel {heel * 1000:5.1f} toe {toe * 1000:5.1f} low {low * 1000:5.1f} mm")
    print(f"frame {f:3d}: " + " | ".join(row))
