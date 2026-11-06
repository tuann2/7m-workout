"""Side plank variations, lying on the right side (the mirror gives the left side).

    python motion_side_plank_family.py soma_tpose.npy OUT.npz VARIANT

VARIANT:
  full       straight support arm, top arm straight up, top leg raised (a star), held
  kneeling   forearm support, knees bent and down, top hand on the hip, held
  crunch     straight support arm, top hand behind the head; the top knee and elbow
             come together and open again, repeated

The body turns about the support (hand or forearm) and the bottom foot or knee.
"""
import os
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import body  # noqa: E402
import soma  # noqa: E402

I = soma.I
rx, ry, rz = soma.rx, soma.ry, soma.rz
N = np.load(sys.argv[1])
OUT = Path(sys.argv[2])
VARIANT = sys.argv[3]
body.set_tpose(N)


def env(name, default):
    return float(os.environ.get(name, default))


HAND = VARIANT in ("full", "crunch")
KNEES = VARIANT == "kneeling"
LOOP = int(env("LOOP", 120 if VARIANT != "crunch" else 96))
BREATH = np.radians(1.0)
A_UP, A_LO = soma.seg(N, "RightArm", "RightForeArm"), soma.seg(N, "RightForeArm", "RightHand")
LIE = rz(np.pi / 2) @ rx(np.pi / 2)      # on the right side, head +Z, chest +X
UP = LIE @ np.array([1.0, 0.0, 0.0])     # the body's left side points up (+Y)
FWD = LIE @ np.array([0.0, 0.0, 1.0])    # the chest faces +X


def body_pose(tilt, breath=0.0):
    R = rx(-tilt) @ LIE
    G = np.repeat(R[None], 77, axis=0)
    soma.setr(G, "Spine1", rx(-tilt) @ rz(np.pi / 2) @ rx(np.pi / 2 + breath))
    soma.setr(G, "Spine2", rx(-tilt) @ rz(np.pi / 2) @ rx(np.pi / 2 - breath))
    soma.setr(G, "Chest", R)
    if KNEES:
        for side in ("Left", "Right"):
            soma.setr(G, f"{side}Shin", R @ rx(np.radians(92)))   # shins back behind
            soma.setr(G, f"{side}Foot", R @ rx(np.radians(92)))
    x = soma.fk(N, G, np.zeros(3))
    if KNEES:
        k = x[I["RightShin"]]
        return G, np.array([0.0, 0.05 - k[1], -k[2]])
    f = x[I["RightFoot"]]
    return G, np.array([0.0, 0.045 - f[1], -f[2]])


def solve(f, lo, hi):
    for _ in range(60):
        m = (lo + hi) / 2
        lo, hi = (m, hi) if f(m) < 0 else (lo, m)
    return (lo + hi) / 2


def shoulder_y(t):
    G, h = body_pose(t)
    return soma.fk(N, G, h)[I["RightArm"], 1]


SUPPORT_Y = soma.WRIST_Y + 0.985 * (A_UP + A_LO) if HAND else 0.05 + A_UP
TILT = solve(lambda t: shoulder_y(t) - SUPPORT_Y, 0.0, np.radians(70))
G0, h0 = body_pose(TILT)
S0 = soma.fk(N, G0, h0)[I["RightArm"]]
if HAND:
    WRIST = np.array([S0[0], soma.WRIST_Y, S0[2]])
else:
    ELBOW = np.array([S0[0], 0.05, S0[2]])
    WRIST = ELBOW + np.array([A_LO * 0.94, 0.0, A_LO * 0.34])


def build(t):
    c = 0.5 - 0.5 * np.cos(2 * np.pi * t / LOOP) if VARIANT == "crunch" else 0.0
    G, hips = body_pose(TILT, BREATH * np.sin(2 * np.pi * t / LOOP))
    x = soma.fk(N, G, hips)
    # Support arm.
    if HAND:
        soma.arm_ik(N, G, x, "Right", WRIST, pole=np.array([0.0, 0.0, -1.0]))
        hand = ry(np.pi)                                 # palm down, fingers toward the chest side
    else:
        soma.arm_ik(N, G, x, "Right", WRIST, pole=np.array([-0.3, -1.0, -0.2]))
        fore = soma.unit(WRIST - ELBOW)
        hand = ry(np.arctan2(fore[2], -fore[0]))
    soma.setr(G, "RightHand", hand)
    # Top arm.
    if VARIANT == "full":
        R, Rf = body.arm_dir(G, "Left", np.array([0.0, 1.0, 0.0]), palm=FWD)
        body.relax_fingers(G, "Left", Rf, np.radians(6))
    elif VARIANT == "kneeling":
        hip = x[I["LeftLeg"]]
        soma.arm_ik(N, G, x, "Left", hip + UP * 0.06 + np.array([0.04, 0.0, 0.03]),
                    pole=UP * 0.6 + np.array([-0.2, 0.0, -0.8]))
    else:
        # Hand behind the head, elbow out; the elbow comes down toward the knee.
        head = x[I["Head"]]
        tgt = head + UP * 0.02 - FWD * 0.06 + np.array([0.0, 0.0, -0.03])
        soma.arm_ik(N, G, x, "Left", tgt, pole=UP * 0.5 + FWD * (0.3 + 0.9 * c) + np.array([0.0, 0.0, -0.6 * c]))
        Rh = soma.frame_from_axes(-FWD, UP)
        body.relax_fingers(G, "Left", G[I["LeftHand"]], np.radians(20))
    # Top leg.
    if VARIANT == "full":
        d = soma.unit(soma.unit(x[I["RightFoot"]] - x[I["RightLeg"]]) + UP * 0.55)
        soma.leg_ik(N, G, x, "Left", x[I["LeftLeg"]] + d * 0.985 * (soma.seg(N, "LeftLeg", "LeftShin")
                                                                    + soma.seg(N, "LeftShin", "LeftFoot")),
                    pole=FWD)
    elif VARIANT == "kneeling":
        foot = x[I["RightFoot"]] + UP * soma.seg(N, "LeftLeg", "RightLeg") * 0.9
        soma.leg_ik(N, G, x, "Left", foot, pole=FWD)
    else:
        down = soma.unit(x[I["RightFoot"]] - x[I["RightLeg"]])       # the body line, toward the feet
        lift = UP * soma.seg(N, "LeftLeg", "RightLeg") * 0.9
        straight = x[I["RightFoot"]] + lift
        knee_in = x[I["LeftLeg"]] + FWD * 0.30 + down * 0.12 + lift * 0.4
        soma.leg_ik(N, G, x, "Left", (1 - c) * straight + c * knee_in, pole=FWD + UP * 0.2)
        soma.setr(G, "LeftFoot", G[I["LeftShin"]] @ rx(np.radians(20) * c))
    return G, hips


frames = [build(t) for t in range(LOOP)]
n = len(frames)
sup = "RightHand" if HAND else "RightForearm"
base = "RightShin" if KNEES else "RightShoe"
X = body.save(OUT, N, frames, contacts={sup: [True] * n, base: [True] * n})
print(f"tilt {np.degrees(TILT):.1f} deg")
