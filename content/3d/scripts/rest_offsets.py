"""Measure how the rig's rest pose differs from SOMA's T-pose where the retargeter's own
alignment cannot see it: the roll of each arm (palm facing) and the tilt of each foot.

    <SkinTokens venv python> rest_offsets.py RIGGED.glb SOMA_TPOSE.npy

Prints, per side, the roll about the forearm that turns the rig's aligned palm onto SOMA's
(palm down in the T-pose), and the pitch the aligned foot gets relative to the rig's own
rest foot (which already stands flat).
"""

import os
import sys

import numpy as np

LAB = os.path.expanduser(os.environ.get("ASSETFURNACE_DIR", "~/tools/image-to-3dlab"))
sys.path.insert(0, os.path.join(LAB, "scripts"))
import kimodo_retarget as kr  # noqa: E402


def load_rig(path):
    import bpy
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(path))
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    bones = arm.data.bones
    parents = {b.name: (b.parent.name if b.parent else None) for b in bones}
    heads = {b.name: np.array(b.head_local) for b in bones}
    up = np.array(arm.matrix_world.to_3x3().normalized()).T @ np.array([0.0, 0.0, 1.0])
    return arm, parents, heads, up


def twist_angle(R, axis):
    """Signed angle of R's twist about `axis` (swing-twist decomposition)."""
    from scipy.spatial.transform import Rotation
    q = Rotation.from_matrix(R).as_quat()  # x, y, z, w
    v = q[:3] @ axis * axis
    t = np.array([*v, q[3]])
    t /= np.linalg.norm(t)
    ang = 2 * np.arctan2(np.linalg.norm(t[:3]), t[3])
    return ang if t[:3] @ axis >= 0 else -ang


def frame(d, s):
    d = d / np.linalg.norm(d)
    s = s - (s @ d) * d
    s /= np.linalg.norm(s)
    return np.stack([d, s, np.cross(d, s)], axis=1)


def offsets(parents, heads, up, tpose):
    mapping, rig_frame = kr.map_skintokens_to_soma(parents, heads, up)
    axes = kr.soma_to_rig_axes(rig_frame)
    align = kr.rest_alignment(parents, heads, mapping, axes, tpose)
    inv = {}
    for b, s in mapping.items():
        inv.setdefault(s, b)
    I = kr.SOMA_INDEX
    out = {}
    for lr in ("Left", "Right"):
        fore, hand = inv[f"{lr}ForeArm"], inv[f"{lr}Hand"]
        idx, pky, mid = inv[f"{lr}HandIndex2"], inv[f"{lr}HandPinky2"], inv[f"{lr}HandMiddle2"]
        R = align[fore]
        rig_f = frame(R @ (heads[mid] - heads[hand]), R @ (heads[idx] - heads[pky]))
        soma_f = frame(axes @ (tpose[I[f"{lr}HandMiddle2"]] - tpose[I[f"{lr}Hand"]]),
                       axes @ (tpose[I[f"{lr}HandIndex2"]] - tpose[I[f"{lr}HandPinky2"]]))
        axis = R @ (heads[hand] - heads[fore])
        axis /= np.linalg.norm(axis)
        roll = twist_angle(soma_f @ rig_f.T, axis)
        foot, toe = inv[f"{lr}Foot"], inv[f"{lr}ToeBase"]
        have = heads[toe] - heads[foot]
        aligned = align[foot] @ have
        tilt = np.degrees(np.arcsin(np.clip((aligned @ up) / np.linalg.norm(aligned), -1, 1))
                          - np.arcsin(np.clip((have @ up) / np.linalg.norm(have), -1, 1)))
        out[lr] = dict(roll=roll, axis=axis, foot_tilt_deg=tilt)
    return out, mapping, axes, align


if __name__ == "__main__":
    arm, parents, heads, up = load_rig(sys.argv[1])
    tpose = np.load(sys.argv[2])
    res, *_ = offsets(parents, heads, up, tpose)
    for lr, r in res.items():
        print(f"{lr}: palm roll needed {np.degrees(r['roll']):+.1f} deg about the forearm; "
              f"foot pitched {r['foot_tilt_deg']:+.1f} deg by the alignment (+ = toe up)")
