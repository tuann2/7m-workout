"""Triceps dip on a chair: hands on the front edge of the seat behind the body, legs
forward with the heels on the floor; the elbows bend straight back to lower the hips and
straighten to rise. The chair is a prop placed under the hands (props.py).

Targets measured from the reference: elbows about 140 degrees at the top and about 93 at
the bottom, knees about 135 degrees, torso about 16 degrees from vertical, hip angle about
110 degrees, one rep in about 3 s, half of it in the lower half.

    python motion_triceps_dip.py soma_tpose.npy triceps-dip.npz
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


SEAT = env("SEAT", 0.45)
ELBOW_TOP = np.radians(env("ELBOW_TOP", 150))
ELBOW_BOTTOM = np.radians(env("ELBOW_BOTTOM", 92))
LEAN = np.radians(env("LEAN", 26))
FEET_Z = env("FEET_Z", 0.96)              # heels this far ahead of the hands
HANDS_BACK = env("HANDS_BACK", 0.20)      # wrists this far behind the hip joints
ONE_LEG = len(sys.argv) > 3 and sys.argv[3] == "one-leg"   # right leg held up straight
TIMES = [int(v) for v in os.environ.get("TIMES", "14,34,10,32" if not ONE_LEG else "12,32,10,32").split(",")]  # top, down, bottom, up

A_UP, A_LO = soma.seg(N, "LeftArm", "LeftForeArm"), soma.seg(N, "LeftForeArm", "LeftHand")
HX = abs(N[I["LeftArm"], 0])
HEEL_Y = 0.075                            # ankle joint over the floor resting on the heel


def torso(G):
    soma.setr(G, "Spine1", soma.rx(LEAN))
    soma.setr(G, "Neck1", soma.rx(0.0))


def shoulder_at(hips):
    G = soma.identity_pose()
    torso(G)
    return soma.fk(N, G, hips)[I["LeftArm"]]


WRIST = {s: np.array([sg * HX * 0.95, SEAT + soma.WRIST_Y, -HANDS_BACK]) for s, sg in body.SIDES}


def hips_for(elbow):
    """Hips height (hips at z = 0) that puts the shoulder at the elbow's reach of the wrist."""
    reach = np.sqrt(A_UP**2 + A_LO**2 - 2 * A_UP * A_LO * np.cos(elbow))
    lo, hi = 0.0, 1.5
    for _ in range(60):
        m = (lo + hi) / 2
        d = np.linalg.norm(shoulder_at(np.array([0.0, m, 0.0])) - WRIST["Left"])
        lo, hi = (m, hi) if d < reach else (lo, m)
    return (lo + hi) / 2


def build(p):
    G = soma.identity_pose()
    torso(G)
    elbow = ELBOW_TOP + (ELBOW_BOTTOM - ELBOW_TOP) * p["d"]
    hips = np.array([0.0, hips_for(elbow), 0.0])
    x = soma.fk(N, G, hips)
    for side, sgn in body.SIDES:
        ankle = np.array([sgn * abs(N[I["LeftLeg"], 0]) * 1.1, HEEL_Y, FEET_Z - HANDS_BACK])
        if ONE_LEG and side == "Right":
            # Straight leg lifted to about level with the hip, toes up.
            soma.setr(G, "RightLeg", soma.rx(-np.radians(98)))
            soma.setr(G, "RightFoot", soma.rx(-np.radians(98) - np.radians(20)))
        else:
            soma.leg_ik(N, G, x, side, ankle, pole=np.array([0.0, 1.0, 0.4]))
            soma.setr(G, f"{side}Foot", soma.rx(-np.radians(35)))  # on the heels, toes up
        soma.arm_ik(N, G, x, side, WRIST[side], pole=np.array([sgn * 0.15, 0.0, -1.0]))
        hand = soma.ry(-sgn * np.pi / 2)  # palm on the seat, fingers forward over the edge
        soma.setr(G, f"{side}Hand", hand)
        body.relax_fingers(G, side, hand, np.radians(18))
    return G, hips


top, bottom = dict(d=0.0), dict(d=1.0)
keys = [(top, TIMES[0]), (top, TIMES[1]), (bottom, TIMES[2]), (bottom, TIMES[3]), (top, 0)]
frames = [build(p) for p in body.timeline(keys)]
X = body.save(OUT, N, frames)
