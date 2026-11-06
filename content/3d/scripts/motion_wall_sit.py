"""Wall sit: back flat on a wall, thighs level, knees about 90 degrees, arms crossed on the
chest, held with slow breathing. The wall is a prop placed against the back (props.py).

Targets measured from the reference: knee about 90 degrees, thighs level, shins about 11
degrees from vertical (feet a little ahead of the knees), torso within about 6 degrees of
vertical, feet about 1.1 hip widths apart.

    python motion_wall_sit.py soma_tpose.npy wall-sit.npz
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


SHIN = np.radians(env("SHIN", 4))
WIDTH = env("WIDTH", 1.1)
LOOP = int(env("LOOP", 120))
ONE_LEG = len(sys.argv) > 3 and sys.argv[3] == "one-leg"   # right leg straight out (left works)
BREATH = np.radians(env("BREATH", 1.5))

L1 = soma.seg(N, "LeftLeg", "LeftShin")
L2 = soma.seg(N, "LeftShin", "LeftFoot")
ANKLE_Y = N[I["LeftFoot"], 1] - N[I["LeftToeBase"], 1] + soma.TOE_Y
HX = abs(N[I["LeftLeg"], 0])


def build(t):
    G = soma.identity_pose()
    b = np.sin(2 * np.pi * t / LOOP)
    soma.setr(G, "Spine2", soma.rx(-BREATH * b))  # chest rises a little on the breath in
    soma.setr(G, "Neck1", np.eye(3))
    hip_y = ANKLE_Y + L2 * np.cos(SHIN)
    hips = np.array([0.0, hip_y - N[I["LeftLeg"], 1], 0.0])
    x = soma.fk(N, G, hips)
    for side, sgn in body.SIDES:
        hipj = x[I[f"{side}Leg"]]
        ankle = np.array([sgn * HX * WIDTH, ANKLE_Y, hipj[2] + L1 + L2 * np.sin(SHIN)])
        if ONE_LEG and side == "Right":
            # The free leg straight out from the hip, level with the thigh, toes up.
            soma.setr(G, "RightLeg", soma.rx(-np.pi / 2 + np.radians(4)))
            soma.setr(G, "RightFoot", soma.rx(-np.pi / 2 + np.radians(4) - np.radians(15)))
            continue
        if ONE_LEG:
            ankle[0] = HX * 0.6                           # the standing foot under the body
        soma.leg_ik(N, G, x, side, ankle, pole=np.array([sgn * 0.15, 0.3, 1.0]))
        soma.setr(G, f"{side}Foot", soma.ry(sgn * np.radians(8)))
    x = soma.fk(N, G, hips)
    # Arms crossed on the chest: forearms level, each hand on the opposite upper arm, the left
    # forearm in front of the right.
    for side, sgn in body.SIDES:
        other = "Right" if side == "Left" else "Left"
        so = x[I[f"{other}Arm"]]
        target = so + np.array([-sgn * 0.01, -0.20 if side == "Left" else -0.24, 0.31 if side == "Left" else 0.27])
        soma.arm_ik(N, G, x, side, target, pole=np.array([sgn * 0.4, -1.0, 0.1]))
        x = soma.fk(N, G, hips)
        fore = soma.unit(x[I[f"{side}Hand"]] - x[I[f"{side}ForeArm"]])
        hand = body.hand_frame(side, fore, np.array([0.0, 0.2, -1.0]))
        soma.setr(G, f"{side}Hand", hand)
        body.relax_fingers(G, side, hand, np.radians(40))
    return G, hips


frames = [build(t) for t in range(LOOP)]
X = body.save(OUT, N, frames)
