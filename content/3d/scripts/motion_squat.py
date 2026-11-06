"""Bodyweight squat with arms reaching forward, in the SOMA-77 format kimodo_retarget.py reads.

Targets measured from the reference: torso lean about 44 degrees at the bottom, thighs near
parallel, arms straight forward a little below horizontal, feet about 1.5 hip widths apart.
Timeline (30 fps): stand, down, hold, up, stand. Feet stay planted. Frame 0 is the standing
T-pose for the retargeter's hip scale.

    python motion_squat.py soma_tpose.npy squat.npz
"""

import os
import sys
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation, Slerp

LAB = os.path.expanduser(os.environ.get("ASSETFURNACE_DIR", "~/tools/image-to-3dlab"))
sys.path.insert(0, os.path.join(LAB, "scripts"))
import kimodo_retarget as kr  # noqa: E402

I = kr.SOMA_INDEX
P = kr.SOMA77_PARENTS
N = np.load(sys.argv[1])
OUT = Path(sys.argv[2])


def env(name, default):
    return float(os.environ.get(name, default))


SHIN_TILT = np.radians(env("SHIN_TILT", 28))     # knees forward of the ankles at the bottom
THIGH = np.radians(env("THIGH", 80))             # thigh from vertical at the bottom
LEAN = np.radians(env("LEAN", 47))               # torso from vertical at the bottom
ARM_DROP = np.radians(env("ARM_DROP", 12))       # arms below horizontal at the bottom
ABD = np.radians(env("ABD", 3.8))                # legs out, for a stance ~1.5 hip widths
TOE_OUT = np.radians(env("TOE_OUT", 10))
TIMES = [int(v) for v in os.environ.get("TIMES", "18,27,39,27,18").split(",")]  # stand,down,hold,up,stand
TOE_Y = 0.03


def rx(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def ry(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def rz(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def subtree(root):
    out, stack = [], [root]
    while stack:
        j = stack.pop()
        out.append(j)
        stack += [k for k, p in enumerate(P) if p == j]
    return out


def fk(G, hips):
    x = np.zeros((77, 3))
    x[0] = hips
    for j, p in enumerate(P):
        if p >= 0:
            x[j] = x[p] + G[p] @ (N[j] - N[p])
    return x


def slerp(a, b, w):
    return Slerp([0, 1], Rotation.from_matrix([a, b]))([w]).as_matrix()[0]


def ease(t):
    return 0.5 - 0.5 * np.cos(np.pi * np.clip(t, 0, 1))


def pose(k):
    """k = 0 standing, 1 at the bottom."""
    G = np.repeat(np.eye(3)[None], 77, axis=0)
    torso = rx(LEAN * k)
    for j in subtree(I["Hips"]):
        G[j] = torso
    for j in subtree(I["Neck1"]):
        G[j] = rx(LEAN * k * 0.55)  # head stays up, eyes forward
    # Keep each ankle's sideways offset from its hip constant while the leg folds (feet stay
    # put, knees track out): the abduction grows as the leg's vertical extent shrinks.
    thigh_len = np.linalg.norm(N[I["LeftShin"]] - N[I["LeftLeg"]])
    shin_len = np.linalg.norm(N[I["LeftFoot"]] - N[I["LeftShin"]])
    vert = thigh_len * np.cos(THIGH * k) + shin_len * np.cos(SHIN_TILT * k)
    abd_k = np.arcsin(np.clip((thigh_len + shin_len) * np.sin(ABD) / vert, -1, 1))
    for side, sgn in (("Left", 1.0), ("Right", -1.0)):
        abd = rz(sgn * abd_k)
        for j in subtree(I[f"{side}Leg"]):
            G[j] = abd @ rx(-THIGH * k)
        for j in subtree(I[f"{side}Shin"]):
            G[j] = abd @ rx(SHIN_TILT * k)
        for j in subtree(I[f"{side}Foot"]):
            G[j] = ry(sgn * TOE_OUT)
        down = rz(-sgn * np.pi / 2)
        forward = rx(ARM_DROP) @ ry(-sgn * np.pi / 2)
        arm = slerp(down, forward, ease(k * 1.15))  # arms arrive a little before the bottom
        for j in subtree(I[f"{side}Arm"]):
            G[j] = arm
    x = fk(G, np.zeros(3))
    ank = (x[I["LeftFoot"]] + x[I["RightFoot"]]) / 2
    toes = min(x[I["LeftToeBase"], 1], x[I["RightToeBase"], 1])
    return G, np.array([-ank[0], TOE_Y - toes, -ank[2]])


ks = [0.0] * TIMES[0]
ks += [ease((i + 1) / TIMES[1]) for i in range(TIMES[1])]
ks += [1.0] * TIMES[2]
ks += [1 - ease((i + 1) / TIMES[3]) for i in range(TIMES[3])]
ks += [0.0] * TIMES[4]

standing = np.repeat(np.eye(3)[None], 77, axis=0)
st_hips = np.array([0.0, TOE_Y - N[I["LeftToeBase"], 1], 0.0])
Gs, H = [standing], [st_hips]
for k in ks:
    G, h = pose(k)
    Gs.append(G)
    H.append(h)
Gs, H = np.array(Gs), np.array(H)
X = np.array([fk(g, h) for g, h in zip(Gs, H)])
foot_drift = np.linalg.norm(X[1:, I["LeftFoot"]] - X[1, I["LeftFoot"]], axis=1).max()
print(f"frames {len(Gs)} ({len(ks) / 30:.2f} s), foot drift {foot_drift * 1000:.1f} mm, "
      f"lowest joint {X[1:, :, 1].min():.3f}, hips y {H[1:, 1].min():.3f}-{H[1:, 1].max():.3f}")
np.savez(OUT, quats=kr.matrices_to_quaternions(Gs).astype(np.float32),
         joints0=X[0].astype(np.float32), hips=H.astype(np.float32), fps=np.float32(30))
print("wrote", OUT)
