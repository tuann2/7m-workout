"""Jumping jacks, two cycles per loop.

Targets measured from the reference: about one cycle per second; arms from about 45
degrees at the sides to about 160 degrees overhead, the elbows bent about 40 degrees at the sides and 55 overhead; feet
from together (about 0.65 hip widths) to wide (about 3 hip widths), wide half the time;
a small hop on each change.

    python motion_jumping_jacks.py soma_tpose.npy jumping-jacks.npz
"""

import os
import sys

import numpy as np

import soma
from soma import I, rx, rz

N = np.load(sys.argv[1])
OUT = sys.argv[2]


def env(name, default):
    return float(os.environ.get(name, default))


CYCLE = int(env("CYCLE", 29))                 # frames per cycle (~0.97 s)
CYCLES = int(env("CYCLES", 2))
ARM_DOWN = np.radians(env("ARM_DOWN", 20))    # arm from hanging, at the bottom
ARM_UP = np.radians(env("ARM_UP", 140))       # arm from hanging, at the top
ELBOW_UP = np.radians(env("ELBOW_UP", 58))    # elbow bend at the top (forearm toward the head)
ELBOW_DOWN = np.radians(env("ELBOW_DOWN", 40))  # elbow bend at the bottom (hands out to the sides)
TWIST = np.radians(env("TWIST", 160))          # arm turned palm-up about its own axis
CURL = np.radians(env("CURL", 12))            # relaxed finger curl per joint (scaled per joint)
FEET_IN = env("FEET_IN", 0.7)                 # ankle width / hip width, feet together
FEET_OUT = env("FEET_OUT", 2.9)               # ankle width / hip width, feet apart
HOP = env("HOP", 0.05)                        # hop height (SOMA metres)
DWELL = env("DWELL", 0.35)                    # share of each half-cycle spent still at the ends

HIP_HALF = abs(N[I["LeftLeg"], 0])
LEG = soma.seg(N, "LeftLeg", "LeftShin") + soma.seg(N, "LeftShin", "LeftFoot")


def phase(t):
    """0 = closed, 1 = open; holds at both ends, eases between. Returns (k, moving 0..1)."""
    u = (t % CYCLE) / CYCLE * 2       # 0..2: first half opens, second half closes
    half, v = divmod(u, 1.0)
    move = np.clip((v - DWELL / 2) / (1 - DWELL), 0, 1)
    k = soma.ease(move) if half == 0 else 1 - soma.ease(move)
    flying = np.sin(np.pi * move) if 0 < move < 1 else 0.0
    return k, flying


def pose(k, flying):
    G = soma.identity_pose()
    width = FEET_IN + (FEET_OUT - FEET_IN) * k
    abd = np.arcsin(np.clip((width * HIP_HALF - HIP_HALF) / LEG, -1, 1))
    knee = np.radians(12) * (1 - flying)          # soft knees when landed
    point = np.radians(25) * flying               # toes point a little in the air
    arm = ARM_DOWN + (ARM_UP - ARM_DOWN) * k
    elbow = ELBOW_DOWN + (ELBOW_UP - ELBOW_DOWN) * k
    for side, sgn in (("Left", 1.0), ("Right", -1.0)):
        soma.setr(G, f"{side}Leg", rz(sgn * abd) @ rx(-knee / 2))
        soma.setr(G, f"{side}Shin", rz(sgn * abd) @ rx(knee / 2))
        soma.setr(G, f"{side}Foot", rx(point))
        # Arms swing in the frontal plane; T-pose arm is along +-X, hanging is rz(-+90).
        # The whole arm is turned palm-up about its own axis first (TWIST), so the elbow
        # bends the way its hinge allows: hands flare out at the bottom, come in over the
        # head at the top. In the untwisted T-pose frame the palm faces -Y and flexion
        # turns the forearm toward it, which is rz(-sgn * angle).
        raise_ = rz(sgn * (arm - np.pi / 2)) @ rx(-TWIST)
        soma.setr(G, f"{side}Arm", raise_)
        soma.setr(G, f"{side}ForeArm", raise_ @ rz(-sgn * elbow))
        # Relaxed hand: fingers curl a little more at each joint, the thumb slightly.
        for finger in ("Index", "Middle", "Ring", "Pinky"):
            for j, curl in ((2, CURL * 0.5), (3, CURL * 1.2), (4, CURL * 1.8)):
                soma.setr(G, f"{side}Hand{finger}{j}", raise_ @ rz(-sgn * (elbow + curl)))
        soma.setr(G, f"{side}HandThumb2", raise_ @ rz(-sgn * (elbow + CURL * 0.4)))
    x = soma.fk(N, G, np.zeros(3))
    low = min(x[I["LeftToeBase"], 1], x[I["RightToeBase"], 1])
    return G, np.array([0.0, soma.TOE_Y - low + HOP * flying, 0.0])


poses = [pose(*phase(t)) for t in range(CYCLE * CYCLES)]
X = soma.save(OUT, N, poses)
w = np.abs(X[1:, I["LeftFoot"], 0] - X[1:, I["RightFoot"], 0]) / (2 * HIP_HALF)
print(f"feet width {w.min():.2f}-{w.max():.2f} hip widths")
soma.report(X)
print("wrote", OUT)
