"""Push-up and rotation: a push-up, then the body turns into a straight-arm side plank with
the top arm reaching to the ceiling, back down, a push-up, and the same to the other side.

Targets measured from the reference: elbows about 165 degrees at the top and about 100 at
the bottom of each push-up, the shoulder line turned to about 80 degrees (nearly stacked)
with the raised arm straight up, the body straight (hip angle above about 155 degrees),
two push-ups and two rotations in about 11 s, a third of the time turned.

    python motion_pushup_rotation.py soma_tpose.npy push-up-and-rotation.npz
"""
import os
import sys
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation, Slerp

sys.path.insert(0, str(Path(__file__).resolve().parent))
import body  # noqa: E402
import soma  # noqa: E402

I = soma.I
rx, ry, rz = soma.rx, soma.ry, soma.rz
N = np.load(sys.argv[1])
OUT = Path(sys.argv[2])
body.set_tpose(N)


def env(name, default):
    return float(os.environ.get(name, default))


HAND_WIDEN = env("HAND_WIDEN", 1.25)
NECK_LIFT = env("NECK_LIFT", 0.25)
ELBOW_POLE = np.array([0.8, 0.3, -0.5])
ROLL = np.radians(env("ROLL", 90))          # body turned about its long axis
SHOULDER_BOTTOM_Y = env("SHOULDER_BOTTOM_Y", 0.27)
TIMES = [int(v) for v in os.environ.get("TIMES", "10,30,28,28,20,28,10").split(",")]
# per side: hold top, down, up, turn out, hold turned, turn back, settle
A_UP, A_LO = soma.seg(N, "LeftArm", "LeftForeArm"), soma.seg(N, "LeftForeArm", "LeftHand")


def body_pose(alpha, roll):
    """Plank tilted `alpha` from vertical, turned `roll` about its own long axis, toes on
    the floor."""
    R = rx(alpha) @ ry(roll)
    G = np.repeat(R[None], 77, axis=0)
    w = min(abs(roll) / ROLL, 1.0)
    toe = Slerp([0, 1], Rotation.from_matrix([np.eye(3), R]))([w]).as_matrix()[0]
    for t in ("LeftToeBase", "RightToeBase"):
        soma.setr(G, t, toe)
    soma.setr(G, "Neck1", R @ rx(-NECK_LIFT))
    x = soma.fk(N, G, np.zeros(3))
    lo = min(x[I["LeftToeBase"], 1], x[I["RightToeBase"], 1])
    mid = (x[I["LeftToeBase"]] + x[I["RightToeBase"]]) / 2
    return G, np.array([-mid[0], soma.TOE_Y - lo, -mid[2]])


def shoulder(alpha, side, roll=0.0):
    G, h = body_pose(alpha, roll)
    return soma.fk(N, G, h)[I[f"{side}Arm"]]


def solve(f, lo, hi):
    for _ in range(60):
        m = (lo + hi) / 2
        lo, hi = (lo, m) if f(lo) * f(m) <= 0 else (m, hi)
    return (lo + hi) / 2


def target(alpha, side):
    s = shoulder(alpha, side)
    return np.array([s[0] * HAND_WIDEN, soma.WRIST_Y, s[2]])


ALPHA_TOP = solve(lambda a: np.linalg.norm(shoulder(a, "Left") - target(a, "Left")) - 0.985 * (A_UP + A_LO),
                  np.radians(30), np.radians(85))
W = {side: target(ALPHA_TOP, side) for side, _ in body.SIDES}
ALPHA_BOTTOM = solve(lambda a: shoulder(a, "Left")[1] - SHOULDER_BOTTOM_Y, ALPHA_TOP, np.radians(89))


def build(p):
    alpha = ALPHA_TOP + (ALPHA_BOTTOM - ALPHA_TOP) * p["down"]
    roll = p["roll"]                       # + turns the left arm up
    if abs(roll) > 1e-3:
        # Turning about the body's axis brings the support shoulder down; tilt the body up
        # about the toes so the support arm stays straight on its planted hand.
        sup = "Right" if roll > 0 else "Left"

        def gap(a):
            G0, h0 = body_pose(a, roll)
            return np.linalg.norm(soma.fk(N, G0, h0)[I[f"{sup}Arm"]] - W[sup]) - 0.985 * (A_UP + A_LO)
        if gap(np.radians(5)) > 0 > gap(alpha):
            alpha = solve(gap, np.radians(5), alpha)
    G, hips = body_pose(alpha, roll)
    x = soma.fk(N, G, hips)
    r = min(abs(roll) / ROLL, 1.0)
    free = "Left" if roll > 0 else "Right"
    for side, sgn in body.SIDES:
        flat = ry(-sgn * np.pi / 2)
        if side == free and r > 0.0:
            # The wrist leaves the floor along an arc to straight overhead; the hand turns
            # from flat to in line with the forearm, palm the way the chest faces.
            S = x[I[f"{side}Arm"]]
            d0 = W[side] - S
            d = soma.unit((1 - r) * soma.unit(d0) + r * np.array([0.0, 1.0, 0.0]))
            L = np.linalg.norm(d0) + (0.985 * (A_UP + A_LO) - np.linalg.norm(d0)) * r
            tgt = S + L * d
            tgt[1] = max(tgt[1], soma.WRIST_Y + 0.12 * np.sin(np.pi * min(r * 2, 1.0)))
            soma.arm_ik(N, G, x, side, tgt, np.array([ELBOW_POLE[0] * sgn, ELBOW_POLE[1], ELBOW_POLE[2]]))
            chest = (rx(alpha) @ ry(roll)) @ np.array([0.0, 0.0, 1.0])
            Gt = G.copy()
            _, Rf = body.arm_dir(Gt, side, np.array([0.0, 1.0, 0.0]), palm=chest)
            hand = Slerp([0, 1], Rotation.from_matrix([flat, Rf]))([r]).as_matrix()[0]
            soma.setr(G, f"{side}Hand", hand)
            body.relax_fingers(G, side, hand, np.radians(6) * r)
        else:
            soma.arm_ik(N, G, x, side, W[side], np.array([ELBOW_POLE[0] * sgn, ELBOW_POLE[1], ELBOW_POLE[2]]))
            soma.setr(G, f"{side}Hand", flat)
    return G, hips


top = dict(down=0.0, roll=0.0)
bottom = dict(down=1.0, roll=0.0)
keys = []
for sgn in (1, -1):
    turned = dict(down=0.0, roll=sgn * ROLL)
    keys += [(top, TIMES[0]), (top, TIMES[1]), (bottom, TIMES[2]), (top, TIMES[3]), (turned, TIMES[4]),
             (turned, TIMES[5]), (top, TIMES[6])]
keys.append((top, 0))
frames = [build(p) for p in body.timeline(keys)]
X = body.save(OUT, N, frames)
