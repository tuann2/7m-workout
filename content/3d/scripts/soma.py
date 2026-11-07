"""Shared helpers for authoring SOMA-77 motions (see README "Motion").

SOMA space: Y up, +X the character's left, +Z forward. A pose is a [77, 3, 3] array of
world rotations relative to the T-pose plus a hips position; joint positions follow from
forward kinematics on the T-pose offsets.
"""

import os
import sys

import numpy as np

LAB = os.path.expanduser(os.environ.get("ASSETFURNACE_DIR", "~/tools/image-to-3dlab"))
sys.path.insert(0, os.path.join(LAB, "scripts"))
import kimodo_retarget as kr  # noqa: E402

I = kr.SOMA_INDEX
P = kr.SOMA77_PARENTS
NAMES = kr.SOMA77
TOE_Y = 0.03     # ball-of-foot joint above the floor when standing on it
WRIST_Y = 0.045  # wrist joint above the floor with the palm flat


def rx(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def ry(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def rz(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def ease(t):
    """Cosine ease 0 -> 1 over t in [0, 1]."""
    return 0.5 - 0.5 * np.cos(np.pi * np.clip(t, 0.0, 1.0))


def subtree(name):
    out, stack = [], [I[name]]
    while stack:
        j = stack.pop()
        out.append(j)
        stack += [k for k, p in enumerate(P) if p == j]
    return out


def identity_pose():
    return np.repeat(np.eye(3)[None], 77, axis=0)


def setr(G, name, R):
    """Give a joint and everything below it the world rotation R."""
    for j in subtree(name):
        G[j] = R


def fk(N, G, hips):
    x = np.zeros((77, 3))
    x[0] = hips
    for j, p in enumerate(P):
        if p >= 0:
            x[j] = x[p] + G[p] @ (N[j] - N[p])
    return x


def seg(N, a, b):
    return float(np.linalg.norm(N[I[b]] - N[I[a]]))


def unit(v):
    return v / np.linalg.norm(v)


def frame_from_axes(d, s):
    d = unit(d)
    s = s - (s @ d) * d
    s = unit(s)
    return np.stack([d, s, np.cross(d, s)], axis=1)


def rot_between(a, b):
    return kr.rotation_between(a, b)


def two_bone(S, T, L1, L2, pole, d0, s0, d0_lo=None):
    """World rotations (upper, lower) for a chain from S reaching T, bending toward `pole`.
    `d0`/`d0_lo` are the segments' rest directions, `s0` the rest bend direction."""
    dvec = T - S
    d = min(np.linalg.norm(dvec), (L1 + L2) * 0.9995)
    u = dvec / np.linalg.norm(dvec)
    along = (L1**2 - L2**2 + d**2) / (2 * d)
    r = np.sqrt(max(L1**2 - along**2, 0.0))
    p = unit(pole - (pole @ u) * u)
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


def arm_ik(N, G, x, side, target, pole):
    """Place a hand's wrist joint at `target` with the elbow bending toward `pole`."""
    a_up, a_lo = seg(N, f"{side}Arm", f"{side}ForeArm"), seg(N, f"{side}ForeArm", f"{side}Hand")
    sgn = 1.0 if side == "Left" else -1.0
    g_up, g_lo = two_bone(x[I[f"{side}Arm"]], target, a_up, a_lo, np.asarray(pole, float),
                          np.array([sgn, 0, 0]), np.array([0.0, 0, 1]))
    setr(G, f"{side}Arm", g_up)
    setr(G, f"{side}ForeArm", g_lo)  # the hand follows; set it afterwards if it needs its own turn


def leg_ik(N, G, x, side, ankle, pole):
    """Place an ankle joint at `ankle` with the knee bending toward `pole`."""
    l_up, l_lo = seg(N, f"{side}Leg", f"{side}Shin"), seg(N, f"{side}Shin", f"{side}Foot")
    thigh0 = unit(N[I[f"{side}Shin"]] - N[I[f"{side}Leg"]])
    shin0 = unit(N[I[f"{side}Foot"]] - N[I[f"{side}Shin"]])
    g_up, g_lo = two_bone(x[I[f"{side}Leg"]], ankle, l_up, l_lo, np.asarray(pole, float),
                          thigh0, np.array([0.0, 0, -1]), shin0)
    setr(G, f"{side}Leg", g_up)
    setr(G, f"{side}Shin", g_lo)


def standing_frame(N):
    G = identity_pose()
    return G, np.array([0.0, TOE_Y - N[I["LeftToeBase"], 1], 0.0])


CONTACT_GROUPS = ("LeftShoe", "RightShoe", "LeftHand", "RightHand", "LeftForearm", "RightForearm",
                  "Pelvis", "Back", "LeftShin", "RightShin", "LeftThigh", "RightThigh")


def save(path, N, poses, fps=30, contacts=None):
    """poses: list of (G, hips). Prepends the standing T-pose frame the retargeter needs.
    contacts (optional): {group: [bool per pose]} for the parts on the floor, groups from
    CONTACT_GROUPS; retarget.py then grounds exactly those instead of guessing."""
    G0, h0 = standing_frame(N)
    Gs = np.array([G0] + [g for g, _ in poses])
    H = np.array([h0] + [h for _, h in poses])
    X = np.array([fk(N, g, h) for g, h in zip(Gs, H)])
    extra = {}
    if contacts:
        C = np.zeros((len(Gs), len(CONTACT_GROUPS)), bool)
        C[0, :2] = True  # the standing T-pose: both shoes down
        for k, v in contacts.items():
            C[1:, CONTACT_GROUPS.index(k)] = np.asarray(v, bool)
        extra = dict(contacts=C, contact_names=np.array(CONTACT_GROUPS))
    np.savez(path, quats=kr.matrices_to_quaternions(Gs).astype(np.float32),
             joints0=X[0].astype(np.float32), hips=H.astype(np.float32), fps=np.float32(fps), **extra)
    return X


def report(X, planted=()):
    """Print the checks every motion script should pass. `planted` = [(joint, frames)]."""
    low = X[1:, :, 1].min()
    j = NAMES[int(X[1:, :, 1].min(0).argmin())]
    print(f"frames {len(X) - 1} ({(len(X) - 1) / 30:.2f} s), lowest joint {low:.3f} ({j})")
    for name, frames in planted:
        pts = X[1:][list(frames), I[name]]
        print(f"  {name} drift {np.linalg.norm(pts - pts[0], axis=1).max() * 1000:.1f} mm")
