"""Put a SOMA-77 motion on the SkinTokens-rigged character and export an animated GLB.

    <SkinTokens venv python> retarget.py RIGGED.glb MOTION.npz OUT.glb [--blend OUT.blend]

Uses AssetFurnace's kimodo_retarget.py for the bone mapping and the per-frame maths, with
three changes to its rest alignment, which only swings each limb bone to point like SOMA's:

* Arm roll. SOMA's T-pose has the palms down; this character was built with the palms
  facing forward. The measured roll (rest_offsets.py) is added to the whole arm chain,
  upper arm to fingertips, so the hand turns with the arm instead of twisting at the
  wrist (a 180 degree hand-only roll pinched the wrists thin).
* Feet. Both rests stand flat, so the rig's foot and toes keep their own rest instead of
  being pitched to SOMA's ankle-to-toe direction (that put the shoes on their heels).
* Arm clearance is off: these motions are authored with the hands where they belong.

After keyframing, ground() moves the body up or down so the contacts the motion puts on
the floor touch it, and level_contacts() tips the body about the lowest contact when feet
and hands or forearms should both touch, or both feet with nothing else (the limbs are not
SOMA's length, so one end hovered otherwise).
"""

import argparse
import os
import sys
from pathlib import Path

import numpy as np

LAB = os.path.expanduser(os.environ.get("ASSETFURNACE_DIR", "~/tools/image-to-3dlab"))
sys.path.insert(0, os.path.join(LAB, "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import kimodo_retarget as kr  # noqa: E402
import rest_offsets  # noqa: E402


def axis_angle(axis, ang):
    axis = axis / np.linalg.norm(axis)
    k = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    return np.eye(3) + np.sin(ang) * k + (1 - np.cos(ang)) * k @ k


CONTACT_SOMA = {
    "LeftShoe": ("LeftFoot", "LeftToeBase", "LeftToeEnd"),
    "RightShoe": ("RightFoot", "RightToeBase", "RightToeEnd"),
}
TOUCH = 0.01  # SOMA metres: a contact joint this close to its resting height touches the floor
WRIST_Y = 0.045


def contact_vertices(mesh, mapping):
    """Vertex indices per contact group, by each vertex's strongest bone."""
    names = {g.index: g.name for g in mesh.vertex_groups}
    out = {k: [] for k in ("LeftShoe", "RightShoe", "LeftHand", "RightHand", "LeftForearm", "RightForearm",
                           "Pelvis", "Back", "LeftShin", "RightShin", "LeftThigh", "RightThigh")}
    for v in mesh.data.vertices:
        best = max(v.groups, key=lambda g: g.weight, default=None)
        if best is None:
            continue
        s = mapping.get(names.get(best.group), "")
        if s == "Hips":
            out["Pelvis"].append(v.index)
        elif s in ("Spine1", "Spine2", "Chest"):
            out["Back"].append(v.index)
        for lr in ("Left", "Right"):
            if s == f"{lr}Leg":
                out[f"{lr}Thigh"].append(v.index)  # back of the thigh when sitting
            if s == f"{lr}Shin":
                out[f"{lr}Shin"].append(v.index)  # the knee is its lowest point when kneeling
            if s in CONTACT_SOMA[f"{lr}Shoe"]:
                out[f"{lr}Shoe"].append(v.index)
            elif s.startswith(f"{lr}Hand"):
                out[f"{lr}Hand"].append(v.index)
                out[f"{lr}Forearm"].append(v.index)
            elif s.startswith(f"{lr}ForeArm"):
                out[f"{lr}Forearm"].append(v.index)
    return {k: np.array(v) for k, v in out.items()}


def world_coords(mesh):
    import bpy
    dg = bpy.context.evaluated_depsgraph_get()
    ev = mesh.evaluated_get(dg)
    me = ev.to_mesh()
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    mw = np.array(ev.matrix_world)
    ev.to_mesh_clear()
    return co.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]


def sole_heel_toe(p):
    """Lowest heel point, lowest toe point (world z) and their distance, for one shoe."""
    flat = p[:, :2] - p[:, :2].mean(0)
    axis = np.linalg.svd(flat, full_matrices=False)[2][0]
    s = flat @ axis
    ankle = p[:, 2] > np.percentile(p[:, 2], 80)   # the high end of a shoe is at the ankle
    if s[ankle].mean() > 0:
        s = -s
    heel_sel, toe_sel = s < np.percentile(s, 20), s > np.percentile(s, 80)
    return p[heel_sel, 2].min(), p[toe_sel, 2].min(), s[toe_sel].mean() - s[heel_sel].mean()


def intended_clearance(g, hips, tpose):
    """Per frame and contact group, how high the motion means it to be above the floor
    (SOMA metres; about 0 when it touches)."""
    I = kr.SOMA_INDEX
    P = kr.SOMA77_PARENTS
    out = []
    rest = None
    for t in range(len(g)):
        x = np.zeros((77, 3))
        x[0] = hips[t]
        for j, p in enumerate(P):
            if p >= 0:
                x[j] = x[p] + g[t, p] @ (tpose[j] - tpose[p])
        if rest is None:
            rest = x.copy()  # frame 0 is the standing T-pose: feet resting on the floor
        row = {}
        for lr in ("Left", "Right"):
            row[f"{lr}Shoe"] = min(x[I[n], 1] - rest[I[n], 1] for n in (f"{lr}Foot", f"{lr}ToeBase"))
            row[f"{lr}Hand"] = x[I[f"{lr}Hand"], 1] - WRIST_Y
            # Forearm on the floor (plank, side plank): elbow and wrist both down.
            fa = max(x[I[f"{lr}ForeArm"], 1], x[I[f"{lr}Hand"], 1]) - WRIST_Y
            row[f"{lr}Forearm"] = fa if fa >= TOUCH else 0.0  # lying on the floor: no gap
        out.append(row)
    return out


def ground(scene, arm, mesh, contacts, floor_z, intended, scale, root_rest, root):
    """Shift the root up or down per frame so every contact that the motion puts on the
    floor touches it (character proportions differ from SOMA's, so feet float or sink
    otherwise). Frames with no contact (a hop) take the shift of their neighbours."""
    n = len(intended)
    shift = np.full(n, np.nan)
    for t in range(n):
        touching = [k for k, v in intended[t].items() if v < TOUCH and len(contacts[k])]
        if not touching:
            continue
        scene.frame_set(t + 1)
        co = world_coords(mesh)
        gaps = [co[contacts[k], 2].min() - floor_z - max(intended[t][k], 0.0) * scale for k in touching]
        shift[t] = -min(gaps)
    known = np.where(~np.isnan(shift))[0]
    if len(known) == 0:
        return
    shift = np.interp(np.arange(n), known, shift[known])
    up_arm = np.array(arm.matrix_world.inverted().to_3x3()) @ np.array([0.0, 0.0, 1.0])
    to_basis = root_rest[:3, :3].T
    pb = arm.pose.bones[root]
    for t in range(n):
        scene.frame_set(t + 1)
        pb.location = pb.location + __import__("mathutils").Vector(to_basis @ (up_arm * shift[t]))
        pb.keyframe_insert("location", frame=t + 1)
    print(f"grounded: shift {shift.min() * 1000:+.1f} to {shift.max() * 1000:+.1f} mm (rig units)")


def level_contacts(scene, arm, mesh, contacts, floor_z, intended, scale, root):
    """When the feet and the hands or forearms are all meant to be on the floor, tip the
    whole body about the lowest contact so the other end comes down too. ground() can
    only move the body up or down, and the character's limbs are not SOMA's length, so
    in a forearm plank the toes touched while the forearms hovered about 4 cm up."""
    from mathutils import Matrix, Vector
    zero = Vector((0.0, 0.0, 1.0))
    worst = 0.0
    for t in range(len(intended)):
        touching = [k for k, v in intended[t].items() if v < TOUCH and len(contacts[k])]
        feet = [k for k in touching if k.endswith("Shoe")]
        hands = [k for k in touching if not k.endswith("Shoe")]
        if not hands and len(feet) == 2:
            feet, hands = feet[:1], feet[1:]   # both shoes down (a lunge): level one against the other
        if not feet or not hands:
            continue
        scene.frame_set(t + 1)
        pb = arm.pose.bones[root]
        for _ in range(6):  # converges in 2-3 passes; a bent body (a bridge) needs more
            co = world_coords(mesh)

            def lowest(keys):
                best = None
                for k in keys:
                    pts = co[contacts[k]]
                    i = np.argmin(pts[:, 2])
                    gap = pts[i, 2] - floor_z - max(intended[t][k], 0.0) * scale
                    if best is None or gap < best[0]:
                        best = (gap, pts[i])
                return best

            (gf, pf), (gh, ph) = lowest(feet), lowest(hands)
            if abs(gh - gf) < 0.001:
                break
            # Pivot on the lower end, bring the higher end down by the difference.
            (glo, plo), (ghi, phi) = ((gf, pf), (gh, ph)) if gf < gh else ((gh, ph), (gf, pf))
            h = Vector((phi[0] - plo[0], phi[1] - plo[1], 0.0))
            ang = np.arctan2(ghi - glo, h.length)
            axis = zero.cross(h).normalized()
            pivot = Vector(plo.tolist())
            W = Matrix.Translation(pivot) @ Matrix.Rotation(ang, 4, axis) @ Matrix.Translation(-pivot)
            pb.matrix = arm.matrix_world.inverted() @ W @ arm.matrix_world @ pb.matrix
            bpy_update()
            worst = max(worst, abs(np.degrees(ang)))
        pb.keyframe_insert("rotation_quaternion", frame=t + 1)
        pb.keyframe_insert("location", frame=t + 1)
    print(f"contacts levelled: body tipped up to {worst:.1f} deg")


def bpy_update():
    import bpy
    bpy.context.view_layer.update()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("rig", type=Path)
    ap.add_argument("motion", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--blend", type=Path)
    ap.add_argument("--tpose", type=Path, help="SOMA T-pose .npy (default: rebuilt from the motion)")
    args = ap.parse_args()

    import bpy
    from mathutils import Matrix

    arm, parents, heads, up = rest_offsets.load_rig(args.rig)
    for o in list(bpy.data.objects):  # SkinTokens' `glTF_not_exported` helper
        if o.type == "MESH" and o.name.startswith("Icosphere"):
            bpy.data.objects.remove(o, do_unlink=True)
    bones = arm.data.bones
    order = [b.name for b in bones if b.parent is None]
    i = 0
    while i < len(order):
        order += [c.name for c in bones[order[i]].children]
        i += 1
    rest = {b.name: np.array(b.matrix_local) for b in bones}
    tails = {b.name: np.array(b.tail_local) for b in bones}

    g, joints0, hips = kr.load_motion(args.motion)
    tpose = np.load(args.tpose) if args.tpose else kr.soma_tpose(g[:1], joints0[None])
    offs, mapping, axes, align = rest_offsets.offsets(parents, heads, up, tpose)

    for lr, o in offs.items():
        turn = axis_angle(o["axis"], o["roll"])
        for b, s in mapping.items():
            if s.startswith(f"{lr}Arm") or s.startswith(f"{lr}ForeArm") or s.startswith(f"{lr}Hand"):
                align[b] = turn @ align[b]
        for b, s in mapping.items():
            if s in (f"{lr}Foot", f"{lr}ToeBase", f"{lr}ToeEnd"):
                align[b] = np.eye(3)
        print(f"{lr}: arm roll {np.degrees(o['roll']):+.1f} deg, foot kept at rest "
              f"(alignment would pitch it {o['foot_tilt_deg']:+.1f} deg)")

    _, frame = kr.map_skintokens_to_soma(parents, heads, up)
    lowest = min(heads[b] @ up for b in heads)
    rig_hip = float(heads[order[0]] @ up - lowest)
    scale = rig_hip / kr.soma_hip_height(joints0[None])

    scene = bpy.context.scene
    scene.render.fps = 30
    scene.frame_start, scene.frame_end = 1, len(g)
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
    mesh = next(o for o in bpy.data.objects if o.type == "MESH")
    contacts = contact_vertices(mesh, mapping)
    inv = {}
    for b, s in mapping.items():
        inv.setdefault(s, b)

    def apply(basis):
        for name, mtx in basis.items():
            arm.pose.bones[name].matrix_basis = Matrix(mtx.tolist())
        bpy.context.view_layer.update()

    def frame0():
        return next(iter(kr.retarget_frames(rest, parents, order, mapping, axes, g[:1], hips[:1], scale,
                                            align, frame, 0.0, None, None)))

    # Shoes flat on the floor when standing: level each sole on the motion's standing
    # T-pose frame. Ankle skin also follows the shin, so the foot alone kept at rest still
    # tipped the shoe a little; measure and correct (two passes).
    for _ in range(3):
        apply(frame0())
        co = world_coords(mesh)
        done = True
        for lr in ("Left", "Right"):
            heel, toe, length = sole_heel_toe(co[contacts[f"{lr}Shoe"]])
            pitch = np.arctan2(heel - toe, length)  # > 0: heel higher, toe down
            if abs(pitch) < np.radians(0.2):
                continue
            done = False
            foot = inv[f"{lr}Foot"]
            d = align[foot] @ (heads[inv[f"{lr}ToeBase"]] - heads[foot])
            lateral = np.cross(up, d)
            turn = axis_angle(lateral, -pitch)  # lowers the heel when it is high (sign checked by measuring)
            for b, s in mapping.items():
                if s in (f"{lr}Foot", f"{lr}ToeBase", f"{lr}ToeEnd"):
                    align[b] = turn @ align[b]
            print(f"{lr}: sole levelled by {np.degrees(pitch):+.1f} deg")
        if done:
            break
    apply(frame0())
    floor_z = world_coords(mesh)[np.concatenate([contacts["LeftShoe"], contacts["RightShoe"]]), 2].min()

    for t, basis in enumerate(kr.retarget_frames(rest, parents, order, mapping, axes, g, hips, scale,
                                                 align, frame, 0.0, None, None), start=1):
        for name, mtx in basis.items():
            pb = arm.pose.bones[name]
            pb.matrix_basis = Matrix(mtx.tolist())
            pb.keyframe_insert("rotation_quaternion", frame=t)
            if parents[name] is None:
                pb.keyframe_insert("location", frame=t)
    print(f"retargeted {len(g)} frames onto {len(order)} bones, hip scale {scale:.3f}")
    intended = intended_clearance(g, hips, tpose)
    declared = np.load(args.motion)
    if "contacts" in declared.files:
        # The motion says which parts are on the floor: those touch (gap 0), others are free.
        names = [str(n) for n in declared["contact_names"]]
        C = declared["contacts"]
        intended = [{k: (0.0 if C[t, names.index(k)] else 1.0) for k in names} for t in range(len(C))]
        print("contacts declared by the motion:", ", ".join(k for k in names if C[1:, names.index(k)].any()))
    ground(scene, arm, mesh, contacts, floor_z, intended, scale, rest[order[0]], order[0])
    level_contacts(scene, arm, mesh, contacts, floor_z, intended, scale, order[0])
    # Tipping keeps the lowest contact where it was, so ground again to put it on the floor.
    ground(scene, arm, mesh, contacts, floor_z, intended, scale, rest[order[0]], order[0])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=str(args.out), export_format="GLB", export_animations=True)
    if args.blend:
        bpy.ops.wm.save_as_mainfile(filepath=str(args.blend))


if __name__ == "__main__":
    main()
