"""Write a push-up clip in the SOMA-77 format that kimodo_retarget.py reads.

SOMA space: Y up, +X = character's left, +Z = forward. Frame 0 is the standing T-pose
(so the retargeter's hip scale and travel are measured from standing); frames 1.. are
two push-up reps that start and end on the same high-plank pose, so they loop.

Body: rigid plank pivoting on the toes. Hands: planted on the floor. Arms: analytic
two-bone IK with elbows pointing back and out.

    python motion_pushup.py soma_tpose.npy pushup.npz
"""

import os
import sys
from pathlib import Path

import numpy as np

LAB = os.path.expanduser(os.environ.get("ASSETFURNACE_DIR", "~/tools/image-to-3dlab"))
sys.path.insert(0, os.path.join(LAB, "scripts"))
import kimodo_retarget as kr  # noqa: E402

I = kr.SOMA_INDEX
P = kr.SOMA77_PARENTS
N = np.load(sys.argv[1])  # T-pose joints, hips at origin
OUT = Path(sys.argv[2])

TOE_Y = 0.03     # ToeBase joint height above the floor
WRIST_Y = 0.045  # wrist joint height with the palm flat
HAND_WIDEN = float(os.environ.get("HAND_WIDEN", 1.5))
HAND_BACK = float(os.environ.get("HAND_BACK", 0.0))   # hands this far toward the feet from the top-pose shoulders (chest level)
NECK_LIFT = 0.25   # rad: neck and head tilt back up from the body line (neutral gaze, face off the floor)
ELBOW_POLE = tuple(float(v) for v in os.environ.get("ELBOW_POLE", "0.8,0.3,-0.5").split(","))  # elbows tucked about 45 degrees to the torso
FPS = 30
REP = int(os.environ.get("REP", 93))         # frames per rep: hold, down, up


def rx(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def ry(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def fk(G, hips):
    x = np.zeros((77, 3))
    x[0] = hips
    for j, p in enumerate(P):
        if p >= 0:
            x[j] = x[p] + G[p] @ (N[j] - N[p])
    return x


def arm_chain(side):
    pre = "Left" if side > 0 else "Right"
    return I[f"{pre}Arm"], I[f"{pre}ForeArm"], I[f"{pre}Hand"]


def subtree(root):
    out, stack = [], [root]
    while stack:
        j = stack.pop()
        out.append(j)
        stack += [k for k, p in enumerate(P) if p == j]
    return out


A_UP = np.linalg.norm(N[I["LeftForeArm"]] - N[I["LeftArm"]])
A_LO = np.linalg.norm(N[I["LeftHand"]] - N[I["LeftForeArm"]])


def body_pose(alpha):
    """Rotations and positions for the plank tilted `alpha` from vertical, toes anchored."""
    R = rx(alpha)
    G = np.repeat(R[None], 77, axis=0)
    for toe in ("LeftToeBase", "RightToeBase"):
        for j in subtree(I[toe]):
            G[j] = np.eye(3)  # toes stay flat on the floor
    for j in subtree(I["Neck1"]):
        G[j] = rx(alpha - NECK_LIFT)
    x = fk(G, np.zeros(3))
    toes = (x[I["LeftToeBase"]] + x[I["RightToeBase"]]) / 2
    hips = np.array([0.0, TOE_Y - toes[1], -toes[2]])
    return G, hips


def shoulder(alpha, side):
    G, hips = body_pose(alpha)
    return fk(G, hips)[arm_chain(side)[0]]


def solve_alpha(f, lo, hi):
    for _ in range(80):
        mid = (lo + hi) / 2
        if f(lo) * f(mid) <= 0:
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2


def wrist_target(alpha_top, side):
    s = shoulder(alpha_top, side)
    return np.array([s[0] * HAND_WIDEN, WRIST_Y, s[2] - HAND_BACK])


# Top: arms almost straight (98.5% reach) with hands under the shoulders.
def reach_gap(a):
    s = shoulder(a, 1)
    w = np.array([s[0] * HAND_WIDEN, WRIST_Y, s[2] - HAND_BACK])
    return np.linalg.norm(s - w) - 0.985 * (A_UP + A_LO)


ALPHA_TOP = solve_alpha(reach_gap, np.radians(30), np.radians(85))
W = {side: wrist_target(ALPHA_TOP, side) for side in (1, -1)}


# Bottom: shoulder joint ~0.26 above the floor, elbows near 90 degrees; the chest surface,
# which sits well below the shoulder joint when face down, is then a few cm off the floor.
SHOULDER_BOTTOM_Y = float(os.environ.get("SHOULDER_BOTTOM_Y", 0.25))


def chest_gap(a):
    return shoulder(a, 1)[1] - SHOULDER_BOTTOM_Y


ALPHA_BOTTOM = solve_alpha(chest_gap, ALPHA_TOP, np.radians(89))


def frame_from_axes(d, s):
    d = d / np.linalg.norm(d)
    s = s - (s @ d) * d
    s /= np.linalg.norm(s)
    return np.stack([d, s, np.cross(d, s)], axis=1)


def pose(alpha):
    G, hips = body_pose(alpha)
    x = fk(G, hips)
    for side in (1, -1):
        ja, jf, jh = arm_chain(side)
        S, Wt = x[ja], W[side]
        dvec = Wt - S
        d = np.linalg.norm(dvec)
        u = dvec / d
        along = (A_UP**2 - A_LO**2 + d**2) / (2 * d)
        r = np.sqrt(max(A_UP**2 - along**2, 0.0))
        pole = np.array([ELBOW_POLE[0] * side, ELBOW_POLE[1], ELBOW_POLE[2]])
        p = pole - (pole @ u) * u
        p /= np.linalg.norm(p)
        E = S + along * u + r * p
        d0 = np.array([float(side), 0, 0])
        s0 = np.array([0.0, 0, 1])
        F0 = frame_from_axes(d0, s0)
        d1 = (E - S) / A_UP
        bend = (Wt - E) - ((Wt - E) @ d1) * d1
        s1 = bend if np.linalg.norm(bend) > 1e-6 else -p
        F1 = frame_from_axes(d1, s1)
        G_up = F1 @ F0.T
        axis = np.cross(F1[:, 0], F1[:, 1])
        d2 = (Wt - E) / A_LO
        F2 = np.stack([d2, np.cross(axis, d2), axis], axis=1)
        G_lo = F2 @ F0.T
        G_hand = ry(-np.pi / 2 if side > 0 else np.pi / 2)
        for j in subtree(ja):
            G[j] = G_up
        for j in subtree(jf):
            G[j] = G_lo
        for j in subtree(jh):
            G[j] = G_hand
    x = fk(G, hips)
    return G, x


def ease(t):
    return 0.5 - 0.5 * np.cos(np.pi * t)


alphas = []
hold = int(os.environ.get("HOLD", 8))
for _ in range(int(os.environ.get("REPS", 1))):
    alphas += [ALPHA_TOP] * hold
    down = (REP - hold) // 2
    up = REP - hold - down
    alphas += [ALPHA_TOP + (ALPHA_BOTTOM - ALPHA_TOP) * ease(i / down) for i in range(1, down + 1)]
    alphas += [ALPHA_BOTTOM + (ALPHA_TOP - ALPHA_BOTTOM) * ease(i / up) for i in range(1, up + 1)]

standing_hips = np.array([0.0, TOE_Y - N[I["LeftToeBase"], 1], 0.0])
Gs, Xs = [np.repeat(np.eye(3)[None], 77, axis=0)], [fk(np.repeat(np.eye(3)[None], 77, axis=0), standing_hips)]
for a in alphas:
    G, x = pose(a)
    Gs.append(G)
    Xs.append(x)
Gs, Xs = np.array(Gs), np.array(Xs)

# Checks: hands planted, nothing under the floor, arms reach.
hand_drift = max(np.linalg.norm(Xs[1:, I["LeftHand"]] - W[1], axis=1).max(),
                 np.linalg.norm(Xs[1:, I["RightHand"]] - W[-1], axis=1).max())
print(f"alpha top {np.degrees(ALPHA_TOP):.1f} deg, bottom {np.degrees(ALPHA_BOTTOM):.1f} deg")
print(f"frames {len(Gs)} (1 standing + {len(alphas)}), hand drift {hand_drift*1000:.2f} mm")
print(f"lowest joint y over clip {Xs[1:, :, 1].min():.3f}")
elbow_deg = []
for x in Xs[1:]:
    a = x[I["LeftForeArm"]] - x[I["LeftArm"]]
    b = x[I["LeftHand"]] - x[I["LeftForeArm"]]
    elbow_deg.append(np.degrees(np.arccos(a @ b / np.linalg.norm(a) / np.linalg.norm(b))))
print(f"elbow flexion range {min(elbow_deg):.0f}-{max(elbow_deg):.0f} deg")

np.savez(OUT, quats=kr.matrices_to_quaternions(Gs).astype(np.float32),
         joints0=Xs[0].astype(np.float32), hips=Xs[:, 0].astype(np.float32),
         fps=np.float32(FPS))
print("wrote", OUT)
