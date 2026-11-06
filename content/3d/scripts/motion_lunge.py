"""Forward lunge, alternating legs, hands on the hips.

Targets measured from the reference: a step of about 0.9-1.0 leg lengths, both knees near
90 degrees at the bottom with the back knee just off the floor, the torso upright, about
5 s per rep with a bit over a third of it low; the back foot rises onto its ball as the
body lowers.

    python motion_lunge.py soma_tpose.npy lunge.npz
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


STEP = env("STEP", 0.88)            # SOMA metres, ankle to ankle along the walk (about 0.95 leg)
DROP = env("DROP", 0.43)            # hips lowered at the bottom
BACK_HEEL = np.radians(env("BACK_HEEL", 55))  # back foot on its ball at the bottom
ARC = env("ARC", 0.06)              # the stepping foot clears the floor
TIMES = [int(v) for v in os.environ.get("TIMES", "20,34,28,30,30,27").split(",")]
# per leg: stand, step out, lower, hold low, rise, step back

ANKLE_Y = N[I["LeftFoot"], 1] - N[I["LeftToeBase"], 1] + soma.TOE_Y
HIP_Y0 = soma.TOE_Y - N[I["LeftToeBase"], 1]  # hips height standing
FOOT = N[I["LeftToeBase"]] - N[I["LeftFoot"]]  # ankle -> ball of the foot, standing


def build(p):
    G = soma.identity_pose()
    lead = "Left" if p["lead"] > 0 else "Right"
    back = "Right" if lead == "Left" else "Left"
    s, d = p["s"], p["d"]                       # step progress 0..1, depth 0..1
    hx = abs(N[I["LeftLeg"], 0])
    front_ankle = np.array([hx if lead == "Left" else -hx, ANKLE_Y + ARC * np.sin(np.pi * s) * (d < 0.01),
                            STEP * s])
    # The back foot stays planted; its heel rises with the depth.
    heel = BACK_HEEL * d
    back_toe = np.array([hx if back == "Left" else -hx, soma.TOE_Y, FOOT[2]])  # planted
    Rb = soma.rx(heel)
    back_ankle = back_toe - Rb @ FOOT
    hips = np.array([0.0, HIP_Y0 - DROP * d - 0.01 * s, STEP * (0.42 * s + 0.06 * d)])
    x = soma.fk(N, G, hips)
    soma.leg_ik(N, G, x, lead, front_ankle, pole=np.array([0.0, 0.0, 1.0]))
    soma.setr(G, f"{lead}Foot", np.eye(3))
    soma.leg_ik(N, G, x, back, back_ankle, pole=np.array([0.0, 0.0, 1.0]))
    soma.setr(G, f"{back}Foot", Rb)
    soma.setr(G, f"{back}ToeBase", np.eye(3))
    x = soma.fk(N, G, hips)
    for side, _ in body.SIDES:
        body.hands_on_hips(G, x, side)
    return G, hips


keys = []
for lead in (1, -1):
    stand = dict(lead=lead, s=0.0, d=0.0)
    out = dict(lead=lead, s=1.0, d=0.0)
    low = dict(lead=lead, s=1.0, d=1.0)
    keys += [(stand, TIMES[0]), (stand, TIMES[1]), (out, TIMES[2]), (low, TIMES[3]), (low, TIMES[4]),
             (out, TIMES[5])]
keys.append((dict(lead=1, s=0.0, d=0.0), 0))
frames = [build(p) for p in body.timeline(keys)]
X = body.save(OUT, N, frames)
