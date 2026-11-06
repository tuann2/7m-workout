"""Props for exercise clips (a wall, a chair), placed where the character touches them.

Used by render_clip.py inside Blender. A prop is described in clips.json:

    {"type": "wall",  "frame": 40, "touch": ["Spine2", "Chest"]}
    {"type": "chair", "frame": 60, "touch": ["LeftFoot", "LeftToeBase"], "place": "under"}
    {"type": "chair", "frame": 2,  "touch": ["LeftHand", "RightHand"], "place": "behind-edge"}

`touch` names SOMA bones; the mesh skinned most strongly to them, at `frame`, decides the
placement, so the prop meets the body exactly however the retarget scaled it:
  wall          front face at the back-most touch point (the character faces -Y)
  chair under   seat top at the lowest touch point, seat centred under it
  chair behind-edge  seat top at the lowest touch point, the seat's front edge just in
                front of it and the chair behind the character (hands on the edge, dips)
Sizes are in metres (the rig is metre scale). Returns the corner points for framing.
"""

import os
import sys

import bpy
import numpy as np
from mathutils import Vector

LAB = os.path.expanduser(os.environ.get("ASSETFURNACE_DIR", "~/tools/image-to-3dlab"))
sys.path.insert(0, os.path.join(LAB, "scripts"))
import kimodo_retarget as kr  # noqa: E402

SEAT_W, SEAT_D, SEAT_T, LEG, BACK_H = 0.44, 0.42, 0.035, 0.035, 0.42


def _material(name, value, rough=0.55):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (value, value, value, 1)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = 0.0
    return m


def _box(name, lo, hi, mat):
    lo, hi = Vector(lo), Vector(hi)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(lo + hi) / 2)
    o = bpy.context.object
    o.name = name
    o.scale = hi - lo
    o.data.materials.append(mat)
    return [Vector((x, y, z)) for x in (lo.x, hi.x) for y in (lo.y, hi.y) for z in (lo.z, hi.z)]


def _touch_points(scene, arm, mesh, bones, frame):
    b = arm.data.bones
    parents = {x.name: (x.parent.name if x.parent else None) for x in b}
    heads = {x.name: np.array(x.head_local) for x in b}
    up = np.array(arm.matrix_world.to_3x3().normalized()).T @ np.array([0.0, 0.0, 1.0])
    mapping, _ = kr.map_skintokens_to_soma(parents, heads, up)
    names = {g.index: g.name for g in mesh.vertex_groups}
    idx = []
    for v in mesh.data.vertices:
        best = max(v.groups, key=lambda g: g.weight, default=None)
        if best is not None and mapping.get(names.get(best.group), "") in bones:
            idx.append(v.index)
    scene.frame_set(frame)
    dg = bpy.context.evaluated_depsgraph_get()
    ev = mesh.evaluated_get(dg)
    me = ev.to_mesh()
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    mw = np.array(ev.matrix_world)
    ev.to_mesh_clear()
    co = co.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]
    return co[idx]


def build(specs, scene, arm, mesh, floor_z, body_top):
    corners = []
    white = _material("prop_white", 0.86)
    wall = _material("prop_wall", 0.80, rough=0.8)
    for i, s in enumerate(specs):
        p = _touch_points(scene, arm, mesh, set(s["touch"]), int(s["frame"]))
        if s["type"] == "wall":
            y = p[:, 1].max()
            cx = p[:, 0].mean()
            corners += _box(f"wall{i}", (cx - 0.45, y, floor_z), (cx + 0.45, y + 0.08, body_top + 0.15), wall)
        elif s["type"] == "chair":
            top = p[:, 2].min()
            cx = p[:, 0].mean()
            if s.get("place", "under") == "under":
                # The character faces -Y and steps forward onto the seat; backrest beyond.
                y0 = p[:, 1].mean() - SEAT_D / 2 + 0.03
                near, far, back_y = y0 + SEAT_D, y0, y0
            else:
                # Hands on the front edge, chair behind the character (+Y).
                near = p[:, 1].max() - 0.06
                far = near + SEAT_D
                back_y = far - LEG
            ylo, yhi = min(near, far), max(near, far)
            seat_lo = top - SEAT_T
            corners += _box(f"seat{i}", (cx - SEAT_W / 2, ylo, seat_lo), (cx + SEAT_W / 2, yhi, top), white)
            for lx in (cx - SEAT_W / 2, cx + SEAT_W / 2 - LEG):
                for ly in (ylo, yhi - LEG):
                    corners += _box(f"leg{i}", (lx, ly, floor_z), (lx + LEG, ly + LEG, seat_lo), white)
                corners += _box(f"post{i}", (lx, back_y, top), (lx + LEG, back_y + LEG, top + BACK_H), white)
            corners += _box(f"rail{i}", (cx - SEAT_W / 2, back_y, top + BACK_H - 0.09),
                            (cx + SEAT_W / 2, back_y + LEG, top + BACK_H), white)
        print(f"prop {s['type']} from {len(p)} touch points at frame {s['frame']}")
    return corners
