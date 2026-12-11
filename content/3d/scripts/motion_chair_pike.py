"""Chair pike push-up: toes on a chair seat, hips high so the body folds at about 90
degrees, arms straight under the shoulders; the elbows bend to lower the head toward the
floor between the hands and straighten again. The chair is a prop under the feet.

Targets from the reference: hips piked about 90 degrees, torso close to vertical upside
down, elbows down to about 90 degrees, one rep in about 3.3 s.

    python motion_chair_pike.py soma_tpose.npy chair-pike-push-up.npz
"""
import os
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import body  # noqa: E402
import soma  # noqa: E402

I = soma.I
rx, ry = soma.rx, soma.ry
unit = soma.unit
N = np.load(sys.argv[1])
OUT = Path(sys.argv[2])
body.set_tpose(N)
TIMES = [int(v) for v in os.environ.get("TIMES", "12,40,8,40").split(",")]
SEAT = 0.45
A_UP, A_LO = soma.seg(N, "LeftArm", "LeftForeArm"), soma.seg(N, "LeftForeArm", "LeftHand")
ARM = A_UP + A_LO
LEG = soma.seg(N, "LeftLeg", "LeftShin") + soma.seg(N, "LeftShin", "LeftFoot")
LEG_MID = (N[I["LeftLeg"]] + N[I["RightLeg"]]) / 2
SH_MID = (N[I["LeftArm"]] + N[I["RightArm"]]) / 2
TORSO = np.linalg.norm(SH_MID - LEG_MID)
FOOT = N[I["LeftToeBase"]] - N[I["LeftFoot"]]
HX = abs(N[I["LeftLeg"], 0])
FEET_Z = -1.22                       # toes on the seat this far behind the hands
RF = rx(np.radians(70))              # on the toes


def circles(c1, r1, c2, r2):
    d = np.linalg.norm(c2 - c1)
    r1, r2 = min(r1, d + r2 - 1e-6), min(r2, d + r1 - 1e-6)
    a = (r1**2 - r2**2 + d**2) / (2 * d)
    h = np.sqrt(max(r1**2 - a**2, 0.0))
    m = c1 + a * (c2 - c1) / d
    perp = np.array([-(c2 - c1)[1], (c2 - c1)[0]]) / d
    s1, s2 = m + h * perp, m - h * perp
    return s1 if s1[1] > s2[1] else s2


def build(p):
    h = 0.97 * ARM + (0.62 * ARM - 0.97 * ARM) * p["d"]          # shoulders over the hands
    sh = np.array([0.0, soma.WRIST_Y + h, -0.06])
    toe = np.array([0.0, SEAT + soma.TOE_Y, FEET_Z])
    ankle = toe - RF @ FOOT
    hz, hy = circles(np.array([sh[2], sh[1]]), TORSO, np.array([ankle[2], ankle[1]]), 0.998 * LEG)
    hip = np.array([0.0, hy, hz])
    d = unit(sh - hip)                                       # trunk, hips -> shoulders (down)
    X = np.array([1.0, 0.0, 0.0])
    X = unit(X - (X @ d) * d)
    R = np.stack([X, d, np.cross(X, d)], axis=1)             # chest toward the legs
    G = np.repeat(R[None], 77, axis=0)
    soma.setr(G, "Neck1", R @ rx(-0.3))
    x0 = soma.fk(N, G, np.zeros(3))
    hips = hip - (x0[I["LeftLeg"]] + x0[I["RightLeg"]]) / 2
    x = soma.fk(N, G, hips)
    for side, sgn in body.SIDES:
        a = toe + np.array([sgn * HX, 0.0, 0.0]) - RF @ FOOT
        soma.leg_ik(N, G, x, side, a, pole=np.array([0.0, -0.3, 1.0]))
        soma.setr(G, f"{side}Foot", RF)
        soma.setr(G, f"{side}ToeBase", np.eye(3))
        w = np.array([sgn * 0.24, soma.WRIST_Y, 0.0])
        soma.arm_ik(N, G, x, side, w, pole=np.array([sgn * 0.6, 0.0, -1.0]))
        soma.setr(G, f"{side}Hand", ry(-sgn * np.pi / 2))
    return G, hips


top, low = dict(d=0.0), dict(d=1.0)
frames = [build(p) for p in body.timeline([(top, TIMES[0]), (top, TIMES[1]), (low, TIMES[2]), (low, TIMES[3]), (top, 0)])]
n = len(frames)
X = body.save(OUT, N, frames, contacts={"LeftHand": [True] * n, "RightHand": [True] * n})
