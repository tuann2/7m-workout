"""Forearm side plank on the right forearm, held, with a slow breath.

Targets measured from the reference: body straight and lifted about 15 degrees from the
floor (shoulders higher than the feet), support elbow under the shoulder, top hand on the
hip, feet stacked. The chest faces the floor camera. The other side is the same clip
mirrored left-right (clips.json "mirror": true).

    python motion_side_plank.py soma_tpose.npy side-plank.npz
"""

import os
import sys

import numpy as np

import body as body_lib
import soma
from soma import I, rx, rz

N = np.load(sys.argv[1])
OUT = sys.argv[2]
ELBOW_Y = float(os.environ.get("ELBOW_Y", 0.05))
BREATH = np.radians(float(os.environ.get("BREATH", 1.0)))
LOOP = int(os.environ.get("LOOP", 120))
FEET_STAGGER = float(os.environ.get("FEET_STAGGER", 0.06))  # top foot slightly ahead of the bottom one

A_UP = soma.seg(N, "RightArm", "RightForeArm")
A_LO = soma.seg(N, "RightForeArm", "RightHand")
# Lying on the right side, head along +Z, chest toward +X: pitch forward, then roll.
LIE = rz(np.pi / 2) @ rx(np.pi / 2)


def body(tilt, breath=0.0):
    """tilt: head end raised this much (radians) about the support point."""
    R = rx(-tilt) @ LIE
    G = np.repeat(R[None], 77, axis=0)
    # Breath: a slight side bend in the mid back, undone at the chest.
    soma.setr(G, "Spine1", rx(-tilt) @ rz(np.pi / 2) @ rx(np.pi / 2 + breath))
    soma.setr(G, "Spine2", rx(-tilt) @ rz(np.pi / 2) @ rx(np.pi / 2 - breath))
    soma.setr(G, "Chest", R)
    x = soma.fk(N, G, np.zeros(3))
    # The outer edge of the bottom (right) foot is on the floor.
    foot = x[I["RightFoot"]]
    return G, np.array([0.0, 0.045 - foot[1], -foot[2]])


def shoulder_y(tilt):
    G, h = body(tilt)
    return soma.fk(N, G, h)[I["RightArm"], 1]


lo, hi = np.radians(0), np.radians(40)
for _ in range(60):
    mid = (lo + hi) / 2
    if shoulder_y(mid) < ELBOW_Y + A_UP:
        lo = mid
    else:
        hi = mid
TILT = (lo + hi) / 2

_G0, _h0 = body(TILT)
_x0 = soma.fk(N, _G0, _h0)
_S = _x0[I["RightArm"]]
ELBOW = np.array([_S[0], ELBOW_Y, _S[2]])
WRIST = ELBOW + np.array([A_LO * 0.94, 0.0, A_LO * 0.34])  # forearm toward the camera, a little toward the head


def pose(breath):
    G, hips = body(TILT, breath)
    x = soma.fk(N, G, hips)
    # Support arm: elbow under the shoulder, forearm on the floor, palm down.
    soma.arm_ik(N, G, x, "Right", WRIST, pole=[-0.3, -1.0, -0.2])
    # Turn about the vertical only, so the palm stays down: ry(t) takes -X to (-cos t, 0, sin t).
    fore = soma.unit(WRIST - ELBOW)
    soma.setr(G, "RightHand", soma.ry(np.arctan2(fore[2], -fore[0])))
    # Top arm straight along the side of the body, hand toward the thigh (as J&J).
    up = soma.unit(x[I["LeftArm"]] - x[I["RightArm"]])  # the body's left side points up
    along = soma.unit(x[I["LeftLeg"]] - x[I["LeftArm"]])
    _, Rf = body_lib.arm_dir(G, "Left", soma.unit(along + up * 0.32), palm=-up, elbow=np.radians(5))
    body_lib.relax_fingers(G, "Left", Rf, np.radians(10))
    # Top foot stacked on the bottom one, a little ahead.
    left_foot = x[I["RightFoot"]] + up * soma.seg(N, "LeftLeg", "RightLeg") * 0.85 + np.array([FEET_STAGGER, 0, 0])
    soma.leg_ik(N, G, x, "Left", left_foot, pole=[1.0, 0.0, 0.2])
    return G, hips


poses = [pose(BREATH * np.sin(2 * np.pi * t / LOOP)) for t in range(LOOP)]
X = soma.save(OUT, N, poses)
x0 = X[1]
hip_ang = np.degrees(np.arccos(np.clip(soma.unit(x0[I["RightArm"]] - x0[I["RightLeg"]]) @ soma.unit(x0[I["RightFoot"]] - x0[I["RightLeg"]]), -1, 1)))
print(f"tilt {np.degrees(TILT):.1f} deg, hip angle {hip_ang:.0f} deg")
soma.report(X, planted=[("RightForeArm", range(LOOP)), ("RightHand", range(LOOP)), ("RightFoot", range(LOOP))])
print("wrote", OUT)
