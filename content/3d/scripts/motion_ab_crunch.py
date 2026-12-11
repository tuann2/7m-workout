"""Abdominal crunch: on the back, knees bent, feet flat; the shoulders curl up off the
floor with the arms reaching toward the knees, then lower.

Targets measured from the reference: knees about 76 degrees, thighs about 44 degrees above
the floor, arms about 40 degrees above the floor, one rep in about 3.2 s with a little over
a third of it in the upper half; the lower back and hips stay on the floor.

    python motion_ab_crunch.py soma_tpose.npy ab-crunch.npz
"""
import os
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import body  # noqa: E402
import soma  # noqa: E402

I = soma.I
N = np.load(sys.argv[1])
OUT = Path(sys.argv[2])
body.set_tpose(N)


def env(name, default):
    return float(os.environ.get(name, default))


KNEE = np.radians(env("KNEE", 76))          # interior knee angle
THIGH = np.radians(env("THIGH", 44))        # thigh above the floor
LIFT = np.radians(env("LIFT", 34))          # spine flexion at the top
TUCK = np.radians(env("TUCK", 60))          # chin toward the chest at the top (the rig damps neck turns)
REACH = np.radians(env("REACH", 40))        # arms above the floor
HIP_Y = env("HIP_Y", 0.10)                  # hip joint above the floor lying down
TIMES = [int(v) for v in os.environ.get("TIMES", "28,28,6,33").split(",")]  # rest, up, hold, down

L1 = soma.seg(N, "LeftLeg", "LeftShin")
L2 = soma.seg(N, "LeftShin", "LeftFoot")
ANKLE_Y = N[I["LeftFoot"], 1] - N[I["LeftToeBase"], 1] + soma.TOE_Y


def build(p):
    B = body.SUPINE
    G = np.repeat(B[None], 77, axis=0)
    lift = p["lift"]
    body.spine(G, flex=lift, base=B, head=B @ soma.rx(lift + TUCK * lift / LIFT + np.radians(8)))
    hips = np.array([0.0, HIP_Y, 0.0])
    x = soma.fk(N, G, hips)
    # Feet flat, toes away from the head; ankles where the knee angle comes out right.
    D = np.sqrt(L1**2 + L2**2 - 2 * L1 * L2 * np.cos(KNEE))
    dy = HIP_Y - ANKLE_Y
    for side, sgn in body.SIDES:
        hipj = x[I[f"{side}Leg"]]
        ankle = np.array([hipj[0], ANKLE_Y, hipj[2] - np.sqrt(max(D**2 - dy**2, 0))])
        soma.leg_ik(N, G, x, side, ankle, pole=np.array([0.0, 1.0, -0.3]))
        soma.setr(G, f"{side}Foot", soma.ry(np.pi))
    x = soma.fk(N, G, hips)
    # Arms straight toward the knees, palms down.
    for side, sgn in body.SIDES:
        d = np.array([-sgn * 0.08, np.sin(p["reach"]), -np.cos(p["reach"])])
        R, Rf = body.arm_dir(G, side, d, palm=np.array([0.0, -1.0, 0.0]))
        body.relax_fingers(G, side, Rf, np.radians(8))
    return G, hips


rest = dict(lift=0.0, reach=REACH)   # arms stay toward the knees at rest too (as J&J)
top = dict(lift=LIFT, reach=REACH)
keys = [(rest, TIMES[0]), (rest, TIMES[1]), (top, TIMES[2]), (top, TIMES[3]), (rest, 0)]
frames = [build(p) for p in body.timeline(keys)]
n = len(frames)
X = body.save(OUT, N, frames, contacts={"LeftShoe": [True] * n, "RightShoe": [True] * n,
                                        "Pelvis": [True] * n, "Back": [True] * n})
