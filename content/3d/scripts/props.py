"""Props for exercise clips (a wall, a chair), placed where the character touches them.

Used by render_clip.py inside Blender. A prop is described in clips.json:

    {"type": "wall",  "frame": 40, "touch": ["Spine2", "Chest"]}
    {"type": "chair", "frame": 60, "touch": ["LeftFoot", "LeftToeBase"], "place": "under"}
    {"type": "chair", "frame": 2,  "touch": ["LeftHand", "RightHand"], "place": "behind-edge"}

`touch` names SOMA bones; the mesh skinned most strongly to them, at `frame`, decides the
placement, so the prop meets the body exactly however the retarget scaled it:
  wall          front face at the back-most touch point (the character faces -Y)
  chair under   seat top at the lowest touch point, seat centred under it, backrest on
                the -Y side ("backrest": "near" puts it on the +Y side)
  chair behind-edge  seat top at the lowest touch point, the seat's front edge just in
                front of it and the chair behind the character (hands on the edge, dips)
  chair rail    the backrest's top rail under the lowest touch point, the chair beside the
                character with its seat away from the body (a hand resting on the chair back)
Sizes are real-world metres, scaled to the rig by its hip height. Returns the corner points for framing.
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
SOMA_HIPS = 1.005   # SOMA hips over its lowest joint, standing (metres)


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
    # Sizes are real-world metres; the rig is smaller than metre scale (its hips stand
    # about 0.44 high against SOMA's 1.0), so scale them by the same ratio.
    heads = [(arm.matrix_world @ b.head_local).z for b in arm.data.bones]
    root = next(b for b in arm.data.bones if b.parent is None)
    k = ((arm.matrix_world @ root.head_local).z - min(heads)) / SOMA_HIPS
    seat_w, seat_d, seat_t, leg, back_h = (k * v for v in (SEAT_W, SEAT_D, SEAT_T, LEG, BACK_H))
    corners = []
    white = _material("prop_white", 0.86)
    wall = _material("prop_wall", 0.80, rough=0.8)
    for i, s in enumerate(specs):
        p = _touch_points(scene, arm, mesh, set(s["touch"]), int(s["frame"]))
        p = p + np.array([0.0, k * float(s.get("shift", 0.0)), 0.0])  # "shift" (metres): move along Y
        if s["type"] == "wall":
            y = p[:, 1].max()
            cx = p[:, 0].mean()
            corners += _box(f"wall{i}", (cx - k * 0.45, y, floor_z), (cx + k * 0.45, y + k * 0.08, body_top + k * 0.15), wall)
        elif s["type"] == "chair" and s.get("place") == "rail":
            # A chair beside the character, its backrest rail under the hand, the seat away
            # from the body (toward -X when the hand is on the right).
            top_r = p[:, 2].min()
            hx, hy = p[:, 0].mean(), p[:, 1].mean()
            side = -1.0 if hx < 0 else 1.0
            x_in, x_out = hx - side * leg / 2, hx + side * (seat_d - leg / 2)
            xlo, xhi = min(x_in, x_out), max(x_in, x_out)
            seat_top = top_r - back_h
            corners += _box(f"seat{i}", (xlo, hy - seat_w / 2, seat_top - seat_t), (xhi, hy + seat_w / 2, seat_top), white)
            px = (x_in - leg / 2, x_in + leg / 2)
            for ly in (hy - seat_w / 2, hy + seat_w / 2 - leg):
                for lx in (xlo, xhi - leg):
                    corners += _box(f"leg{i}", (lx, ly, floor_z), (lx + leg, ly + leg, seat_top - seat_t), white)
                corners += _box(f"post{i}", (min(px) + k * 0.002, ly + k * 0.002, seat_top - k * 0.01),
                                (max(px) - k * 0.002, ly + leg - k * 0.002, top_r), white)
            corners += _box(f"rail{i}", (min(px) + k * 0.004, hy - seat_w / 2 + leg, top_r - k * 0.09),
                            (max(px) - k * 0.004, hy + seat_w / 2 - leg, top_r - k * 0.005), white)
        elif s["type"] == "chair":
            top = p[:, 2].min()
            cx = p[:, 0].mean()
            if s.get("place", "under") == "under":
                # The character faces -Y and steps forward onto the seat; backrest beyond.
                y0 = p[:, 1].mean() - seat_d / 2 - k * 0.03
                near, far, back_y = y0 + seat_d, y0, y0
                if s.get("backrest") == "near":  # backrest on the +Y side (behind the feet)
                    back_y = y0 + seat_d - leg
            else:
                # Hands on the front edge, chair behind the character (+Y).
                near = p[:, 1].max() - k * 0.06
                far = near + seat_d
                back_y = far - leg
            ylo, yhi = min(near, far), max(near, far)
            seat_lo = top - seat_t
            corners += _box(f"seat{i}", (cx - seat_w / 2, ylo, seat_lo), (cx + seat_w / 2, yhi, top), white)
            for lx in (cx - seat_w / 2, cx + seat_w / 2 - leg):
                for ly in (ylo, yhi - leg):
                    corners += _box(f"leg{i}", (lx, ly, floor_z), (lx + leg, ly + leg, seat_lo), white)
                corners += _box(f"post{i}", (lx + k * 0.002, back_y + k * 0.002, top - k * 0.01), (lx + leg - k * 0.002, back_y + leg - k * 0.002, top + back_h + k * 0.01), white)
            # Rail between the posts, a little thinner so no faces coincide.
            corners += _box(f"rail{i}", (cx - seat_w / 2 + leg, back_y + k * 0.004, top + back_h - k * 0.10),
                            (cx + seat_w / 2 - leg, back_y + leg - k * 0.004, top + back_h - k * 0.01), white)
        print(f"prop {s['type']} from {len(p)} touch points at frame {s['frame']}")
    return corners
