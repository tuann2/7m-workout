"""Forearm plank, held, with a slow breath so the loop does not look frozen.

Targets measured from the reference: elbows under the shoulders (upper arm near vertical),
elbow about 95-100 degrees, body nearly straight, shoulders a little above the ankles.
One 4-second loop.

    python motion_plank.py soma_tpose.npy plank.npz
"""

import os
import sys

import numpy as np

import body as body_lib
import soma
from soma import I, rx, ry

N = np.load(sys.argv[1])
OUT = sys.argv[2]
ELBOW_Y = float(os.environ.get("ELBOW_Y", 0.05))      # elbow joint above the floor (forearm on the mat)
FOREARM_IN = np.radians(float(os.environ.get("FOREARM_IN", 25)))  # forearms angle in so the hands meet (clasped, as J&J)
NECK_LIFT = float(os.environ.get("NECK_LIFT", 0.35))   # rad, head up from the body line (gaze just ahead)
BREATH = np.radians(float(os.environ.get("BREATH", 1.2)))
LOOP = int(os.environ.get("LOOP", 120))                # frames (4 s)
KNEELING = len(sys.argv) > 3 and sys.argv[3] == "kneeling"  # knees down, shins up (easier)
KNEE_Y = 0.055

A_UP = soma.seg(N, "LeftArm", "LeftForeArm")
A_LO = soma.seg(N, "LeftForeArm", "LeftHand")


def body(alpha, breath=0.0):
    G = soma.identity_pose()
    soma.setr(G, "Hips", rx(alpha))
    # Breath in the mid back only; the chest turns back so the shoulders (and the planted
    # forearms below them) stay put.
    soma.setr(G, "Spine1", rx(alpha + breath))
    soma.setr(G, "Spine2", rx(alpha - breath))
    soma.setr(G, "Chest", rx(alpha))
    soma.setr(G, "Neck1", rx(alpha - NECK_LIFT))
    if KNEELING:
        for side, sgn in (("Left", 1.0), ("Right", -1.0)):
            soma.setr(G, f"{side}Shin", rx(np.radians(102)) @ soma.rz(sgn * np.radians(4)))
            soma.setr(G, f"{side}Foot", rx(np.radians(150)))
        x = soma.fk(N, G, np.zeros(3))
        knees = (x[I["LeftShin"]] + x[I["RightShin"]]) / 2
        return G, np.array([0.0, KNEE_Y - knees[1], -knees[2]])
    for toe in ("LeftToeBase", "RightToeBase"):
        soma.setr(G, toe, np.eye(3))
    x = soma.fk(N, G, np.zeros(3))
    toes = (x[I["LeftToeBase"]] + x[I["RightToeBase"]]) / 2
    return G, np.array([0.0, soma.TOE_Y - toes[1], -toes[2]])


def shoulder_y(alpha):
    G, h = body(alpha)
    return soma.fk(N, G, h)[I["LeftArm"], 1]


# Body angle where the shoulders sit one upper arm above the elbows.
lo, hi = (np.radians(40), np.radians(89.5)) if KNEELING else (np.radians(60), np.radians(89.5))
for _ in range(60):
    mid = (lo + hi) / 2
    if shoulder_y(mid) > ELBOW_Y + A_UP:
        lo = mid
    else:
        hi = mid
ALPHA = (lo + hi) / 2


# Forearms planted where the still pose puts them; breathing must not slide them.
_G0, _h0 = body(ALPHA)
_x0 = soma.fk(N, _G0, _h0)
WRIST = {}
for _side, _sgn in (("Left", 1.0), ("Right", -1.0)):
    _S = _x0[I[f"{_side}Arm"]]
    WRIST[_side] = (np.array([_S[0], ELBOW_Y, _S[2]])
                    + np.array([-_sgn * np.sin(FOREARM_IN), 0.0, np.cos(FOREARM_IN)]) * A_LO)


def pose(breath):
    G, hips = body(ALPHA, breath)
    x = soma.fk(N, G, hips)
    for side, sgn in (("Left", 1.0), ("Right", -1.0)):
        soma.arm_ik(N, G, x, side, WRIST[side], pole=[0.3 * sgn, -1.0, -0.4])
        # Hands clasped: on their edge, palms facing each other, fingers curled round.
        fore = np.array([-sgn * np.sin(FOREARM_IN), 0.0, np.cos(FOREARM_IN)])
        hand = body_lib.hand_frame(side, fore, np.array([-sgn, -0.10, 0.0]))
        soma.setr(G, f"{side}Hand", hand)
        body_lib.fist(G, side, hand, np.radians(32))
    return G, hips


poses = [pose(BREATH * np.sin(2 * np.pi * t / LOOP)) for t in range(LOOP)]
contacts = None
if KNEELING:
    n = len(poses)
    contacts = {k: [True] * n for k in ("LeftShin", "RightShin", "LeftForearm", "RightForearm")}
X = soma.save(OUT, N, poses, contacts=contacts)
print(f"body angle {np.degrees(ALPHA):.1f} deg from vertical")
soma.report(X, planted=[("LeftForeArm", range(LOOP)), ("RightForeArm", range(LOOP)),
                        ("LeftToeBase", range(LOOP))])
print("wrote", OUT)
