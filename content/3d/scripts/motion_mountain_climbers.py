"""Mountain climber in the SOMA-77 format kimodo_retarget.py reads.

High plank: shoulders stay over the planted hands. Legs take turns driving the knee toward
the chest. As a knee comes in the hips lift a little (the torso pikes about the fixed
shoulders), which is what keeps the knee off the floor. The standing leg stays on its toe
and lets the heel rise as needed. Frame 0 is the standing T-pose (for the retargeter's hip
scale); frames 1.. loop.

    python motion_mountain_climbers.py soma_tpose.npy mountain_climbers.npz
Tunables via env: HIP_FLEX, KNEE_FLEX (deg at full drive), HIP_RISE (deg of torso pike).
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
N = np.load(sys.argv[1])
OUT = Path(sys.argv[2])

TOE_Y, WRIST_Y, HAND_WIDEN = 0.03, 0.045, 1.2
NECK_LIFT = 0.25
DRIVE = 15  # frames per knee drive (0.5 s)
HIP_FLEX = np.radians(float(os.environ.get("HIP_FLEX", 100)))
KNEE_FLEX = np.radians(float(os.environ.get("KNEE_FLEX", 100)))
HIP_RISE = np.radians(float(os.environ.get("HIP_RISE", 5)))
FOOT_POINT = np.radians(80)


def rx(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def ry(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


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


def seg(a, b):
    return np.linalg.norm(N[I[b]] - N[I[a]])


def frame_from_axes(d, s):
    d = d / np.linalg.norm(d)
    s = s - (s @ d) * d
    s /= np.linalg.norm(s)
    return np.stack([d, s, np.cross(d, s)], axis=1)


def two_bone(S, T, L1, L2, pole, d0, s0, d0_lo=None):
    """World rotations (upper, lower) for a chain from S reaching T, bending toward `pole`.
    `d0`/`d0_lo` are each segment's own rest direction (they need not be collinear)."""
    dvec = T - S
    d = min(np.linalg.norm(dvec), (L1 + L2) * 0.9995)
    u = dvec / np.linalg.norm(dvec)
    along = (L1**2 - L2**2 + d**2) / (2 * d)
    r = np.sqrt(max(L1**2 - along**2, 0.0))
    p = pole - (pole @ u) * u
    p /= np.linalg.norm(p)
    E = S + along * u + r * p
    T = S + u * d
    F0 = frame_from_axes(d0, s0)
    d1 = (E - S) / L1
    bend = (T - E) - ((T - E) @ d1) * d1
    F1 = frame_from_axes(d1, bend if np.linalg.norm(bend) > 1e-6 else -p)
    axis = np.cross(F1[:, 0], F1[:, 1])
    d2 = (T - E) / L2
    F2 = np.stack([d2, np.cross(axis, d2), axis], axis=1)
    F0_lo = frame_from_axes(d0 if d0_lo is None else d0_lo, s0)
    return F1 @ F0.T, F2 @ F0_lo.T


def pitch_between(a, b):
    """Rotation about X turning direction a onto direction b (YZ components)."""
    ang = np.arctan2(b[2], b[1]) - np.arctan2(a[2], a[1])  # rx(t) adds t to atan2(z, y)
    return rx(ang)


A_UP, A_LO = seg("LeftArm", "LeftForeArm"), seg("LeftForeArm", "LeftHand")
L_UP, L_LO = seg("LeftLeg", "LeftShin"), seg("LeftShin", "LeftFoot")
FOOT_VEC = N[I["LeftToeBase"]] - N[I["LeftFoot"]]  # ankle -> ball of foot, rest
THIGH0 = (N[I["LeftShin"]] - N[I["LeftLeg"]]) / L_UP     # rest directions (not collinear)
SHIN0 = (N[I["LeftFoot"]] - N[I["LeftShin"]]) / L_LO


def plank(alpha):
    R = rx(alpha)
    G = np.repeat(R[None], 77, axis=0)
    for toe in ("LeftToeBase", "RightToeBase"):
        for j in subtree(I[toe]):
            G[j] = np.eye(3)
    for j in subtree(I["Neck1"]):
        G[j] = rx(alpha - NECK_LIFT)
    x = fk(G, np.zeros(3))
    toes = (x[I["LeftToeBase"]] + x[I["RightToeBase"]]) / 2
    return G, np.array([0.0, TOE_Y - toes[1], -toes[2]])


# Plank angle where straight arms reach the floor with wrists under the shoulders.
lo, hi = np.radians(40), np.radians(85)
for _ in range(80):
    mid = (lo + hi) / 2
    G, h = plank(mid)
    s = fk(G, h)[I["LeftArm"]]
    if s[1] - WRIST_Y > 0.985 * (A_UP + A_LO):
        lo = mid
    else:
        hi = mid
ALPHA = (lo + hi) / 2
G0, HIPS0 = plank(ALPHA)
X0 = fk(G0, HIPS0)
SHOULDERS0 = (X0[I["LeftArm"]] + X0[I["RightArm"]]) / 2
W = {side: np.array([X0[I["LeftArm" if side > 0 else "RightArm"]][0] * HAND_WIDEN, WRIST_Y,
                     X0[I["LeftArm" if side > 0 else "RightArm"]][2]]) for side in (1, -1)}
TOE0 = {pre: X0[I[f"{pre}ToeBase"]] for pre in ("Left", "Right")}


def upper_body(pike):
    """Torso pitched `pike` past the plank line, shoulders held where they were."""
    a = ALPHA + pike
    G = np.repeat(rx(a)[None], 77, axis=0)
    for j in subtree(I["Neck1"]):
        G[j] = rx(a - NECK_LIFT)
    x = fk(G, np.zeros(3))
    mid = (x[I["LeftArm"]] + x[I["RightArm"]]) / 2
    return G, SHOULDERS0 - mid


def arms(G, x):
    for side in (1, -1):
        pre = "Left" if side > 0 else "Right"
        g_up, g_lo = two_bone(x[I[f"{pre}Arm"]], W[side], A_UP, A_LO,
                              np.array([0.45 * side, 0.15, -0.88]),
                              np.array([float(side), 0, 0]), np.array([0.0, 0, 1]))
        for j in subtree(I[f"{pre}Arm"]):
            G[j] = g_up
        for j in subtree(I[f"{pre}ForeArm"]):
            G[j] = g_lo
        for j in subtree(I[f"{pre}Hand"]):
            G[j] = ry(-np.pi / 2 if side > 0 else np.pi / 2)


def standing_leg(G, x, pre):
    """Hip to the planted ball of the foot: the ankle may rise around the toe (heel up)."""
    H, T = x[I[f"{pre}Leg"]], TOE0[pre]
    rest_ankle = X0[I[f"{pre}Foot"]]
    A = rest_ankle
    for ang in np.radians(np.linspace(0, 70, 141)):
        cand = T + rx(ang) @ (rest_ankle - T)
        cand_b = T + rx(-ang) @ (rest_ankle - T)
        ok = [c for c in (cand, cand_b) if np.linalg.norm(c - H) <= 0.999 * (L_UP + L_LO)]
        if ok:
            A = ok[0]
            break
    g_up, g_lo = two_bone(H, A, L_UP, L_LO, np.array([0.0, -1.0, 0.2]),
                          THIGH0, np.array([0.0, 0, -1]), SHIN0)
    for j in subtree(I[f"{pre}Leg"]):
        G[j] = g_up
    for j in subtree(I[f"{pre}Shin"]):
        G[j] = g_lo
    G[I[f"{pre}Foot"]] = pitch_between(FOOT_VEC, T - A)
    for j in subtree(I[f"{pre}ToeBase"]):
        G[j] = np.eye(3)


def ease(t):
    return 0.5 - 0.5 * np.cos(np.pi * t)


ANKLE_CLEAR = 0.10   # driving ankle joint stays at least this high once the foot is off
TOE_CLEAR = 0.02     # driving toe joints stay at least this high


def driving_leg(G, x, pre, k):
    """Thigh swings toward the chest; the knee bends at least enough to keep the ankle up;
    the foot turns toward trailing, at least enough to keep the toes off the floor."""
    H = x[I[f"{pre}Leg"]]
    beta = ALPHA - HIP_FLEX * k ** 1.3   # thigh passes vertical late, once the hips are up
    knee = H + rx(beta) @ (N[I[f"{pre}Shin"]] - N[I[f"{pre}Leg"]])
    shin = beta + KNEE_FLEX * k
    clear = ANKLE_CLEAR * min(1.0, 4 * k)   # ramp in: the foot starts on the floor
    while (knee + rx(shin) @ (N[I[f"{pre}Foot"]] - N[I[f"{pre}Shin"]]))[1] < clear and shin < beta + np.pi:
        shin += np.radians(1)
    ankle = knee + rx(shin) @ (N[I[f"{pre}Foot"]] - N[I[f"{pre}Shin"]])
    point = ALPHA + (FOOT_TRAIL - ALPHA) * k
    blend = min(1.0, 3 * k)  # toes leave the floor last

    def toes_low(pt):
        tb = ankle + rx(pt) @ FOOT_VEC
        te = tb + rx(pt * blend) @ (N[I[f"{pre}ToeEnd"]] - N[I[f"{pre}ToeBase"]])
        return min(tb[1], te[1])

    while toes_low(point) < TOE_CLEAR * min(1.0, 4 * k) and point < FOOT_TRAIL + np.radians(30):
        point += np.radians(1)
    for j in subtree(I[f"{pre}Leg"]):
        G[j] = rx(beta)
    for j in subtree(I[f"{pre}Shin"]):
        G[j] = rx(shin)
    for j in subtree(I[f"{pre}Foot"]):
        G[j] = rx(point)
    for j in subtree(I[f"{pre}ToeBase"]):
        G[j] = rx(point * blend)


_trail = np.array([0.0, 0.25, -1.0])  # ankle -> ball of foot at full drive: backward, a bit up
FOOT_TRAIL = np.arctan2(_trail[2], _trail[1]) - np.arctan2(FOOT_VEC[2], FOOT_VEC[1])
FOOT_TRAIL += 2 * np.pi * np.round((ALPHA - FOOT_TRAIL) / (2 * np.pi))  # nearest turn to ALPHA


from scipy.spatial.transform import Rotation, Slerp  # noqa: E402

STYLE = os.environ.get("STYLE", "running")   # running: legs switch continuously; alternate: one at a time
CYCLE = int(os.environ.get("CYCLE", 26))     # frames per left+right cycle (running)
CYCLES = int(os.environ.get("CYCLES", 2))
BASE_PIKE = np.radians(float(os.environ.get("BASE_PIKE", 17)))  # constant torso pike (hips up)
PLANT = float(os.environ.get("PLANT", 0.3))  # drive amount below which the leg blends to a planted toe


def leg_joints(pre):
    return [j for root in ("Leg",) for j in subtree(I[f"{pre}{root}"])]


def blend_leg(G, G_a, G_b, pre, w):
    for j in leg_joints(pre):
        G[j] = Slerp([0, 1], Rotation.from_matrix([G_a[j], G_b[j]]))([w]).as_matrix()[0]


def leg_at(G, x, pre, k):
    """Planted toe near k=0, free drive above PLANT, blended in between."""
    if k <= 0:
        standing_leg(G, x, pre)
        return
    G_plant, G_drive = G.copy(), G.copy()
    standing_leg(G_plant, x, pre)
    driving_leg(G_drive, x, pre, k)
    w = 1.0 if k >= PLANT else ease(k / PLANT)
    blend_leg(G, G_plant, G_drive, pre, w)


frames_G = [np.repeat(np.eye(3)[None], 77, axis=0)]
frames_X = [fk(frames_G[0], np.array([0.0, TOE_Y - N[I["LeftToeBase"], 1], 0.0]))]
planted = []  # (frame, leg) pairs that should sit on their toe
if STYLE == "running":
    for i in range(CYCLE * CYCLES):
        ph = (i % CYCLE) / CYCLE
        kl = 0.5 - 0.5 * np.cos(2 * np.pi * ph)
        kr_ = 0.5 - 0.5 * np.cos(2 * np.pi * (ph + 0.5))
        G, hips = upper_body(BASE_PIKE + HIP_RISE * max(kl, kr_))
        x = fk(G, hips)
        leg_at(G, x, "Left", kl)
        leg_at(G, x, "Right", kr_)
        for pre, k in (("Left", kl), ("Right", kr_)):
            if k <= 0.02:
                planted.append((len(frames_G), pre))
        x = fk(G, hips)
        arms(G, x)
        frames_G.append(G)
        frames_X.append(fk(G, hips))
else:
    schedule = [(p, o) for _ in range(2) for p, o in (("Left", "Right"), ("Right", "Left"))
                for _ in range(DRIVE)]
    for i, (pre, other) in enumerate(schedule):
        k = ease(1 - abs(2 * (i % DRIVE) / DRIVE - 1))
        G, hips = upper_body(BASE_PIKE + HIP_RISE * k)
        x = fk(G, hips)
        standing_leg(G, x, other)
        planted.append((len(frames_G), other))
        leg_at(G, x, pre, k)
        x = fk(G, hips)
        arms(G, x)
        frames_G.append(G)
        frames_X.append(fk(G, hips))
Gs, Xs = np.array(frames_G), np.array(frames_X)

hand_drift = max(np.linalg.norm(Xs[1:, I["LeftHand"]] - W[1], axis=1).max(),
                 np.linalg.norm(Xs[1:, I["RightHand"]] - W[-1], axis=1).max())
toe_drift = max([np.linalg.norm(Xs[t, I[f"{o}ToeBase"]] - TOE0[o]) for t, o in planted] or [0.0])
low = np.unravel_index(Xs[1:, :, 1].argmin(), Xs[1:, :, 1].shape)
knee = [np.degrees(np.arccos(np.clip(((x[I["LeftShin"]] - x[I["LeftLeg"]]) @ (x[I["LeftFoot"]] - x[I["LeftShin"]]))
        / L_UP / L_LO, -1, 1))) for x in Xs[1:]]
hip_y = Xs[1:, 0, 1]
print(f"plank alpha {np.degrees(ALPHA):.1f} deg, frames {len(Gs)}")
print(f"drift: hands {hand_drift*1000:.1f} mm, standing toe {toe_drift*1000:.1f} mm")
print(f"lowest joint y {Xs[1:, :, 1].min():.3f} ({kr.SOMA77[low[1]]}), knee flexion "
      f"{min(knee):.0f}-{max(knee):.0f} deg, hips y {hip_y.min():.3f}-{hip_y.max():.3f}")
np.savez(OUT, quats=kr.matrices_to_quaternions(Gs).astype(np.float32),
         joints0=Xs[0].astype(np.float32), hips=Xs[:, 0].astype(np.float32), fps=np.float32(30))
print("wrote", OUT)
