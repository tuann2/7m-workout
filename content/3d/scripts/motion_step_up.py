"""Step-up onto a chair: one foot onto the seat, drive up to stand on the chair, step back
down, then lead with the other leg. The chair is a prop placed under the feet (props.py).

Targets measured from the reference: about 2.5 s per step-up, four in about 10 s (two per
leading leg here), the torso leaning forward up to about 25 degrees as the foot goes up, the
lead knee about 55-70 degrees at its most bent, the arms swinging with the legs.

    python motion_step_up.py soma_tpose.npy step-up.npz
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


SEAT = env("SEAT", 0.45)            # seat height (SOMA metres)
SEAT_Z = env("SEAT_Z", 0.55)        # where a foot stands on the seat, ahead of the start
LEAN = np.radians(env("LEAN", 45))  # spine tilt while stepping (measures about 20-25)
TIMES = [int(v) for v in os.environ.get("TIMES", "12,30,30,12,30,34").split(",")]
# per lead: stand, one foot up, rise onto the chair, stand on it, trail foot down, lead foot down

ANKLE_Y = N[I["LeftFoot"], 1] - N[I["LeftToeBase"], 1] + soma.TOE_Y
HIP_Y0 = soma.TOE_Y - N[I["LeftToeBase"], 1]
HX = abs(N[I["LeftLeg"], 0])


def foot_path(s):
    """Ankle (y, z) from the floor (s = 0) to the seat (s = 1): up first, then forward."""
    up = soma.ease(min(1.0, s * 1.6))
    fwd = soma.ease(max(0.0, (s - 0.25) / 0.75))
    y = ANKLE_Y + SEAT * up + 0.07 * np.sin(np.pi * s)
    return y, SEAT_Z * fwd


def build(p):
    G = soma.identity_pose()
    soma.setr(G, "Spine1", soma.rx(LEAN * p["lean"]))
    soma.setr(G, "Neck1", soma.rx(LEAN * p["lean"] * 0.3))
    ank = {}
    for side, sgn in body.SIDES:
        y, z = foot_path(p[side])
        ank[side] = np.array([sgn * HX, y, z])
    w = p["w"]                                  # 0: weight over the floor, 1: over the seat
    hips = np.array([0.0, HIP_Y0 + SEAT * p["up"] - 0.09 * p["crouch"], SEAT_Z * (0.25 * p["fwd"] + w)])
    x = soma.fk(N, G, hips)
    for side, sgn in body.SIDES:
        soma.leg_ik(N, G, x, side, ank[side], pole=np.array([sgn * 0.1, 0.0, 1.0]))
        soma.setr(G, f"{side}Foot", soma.rx(-0.25 * np.sin(np.pi * p[side])) if 0 < p[side] < 1 else np.eye(3))
    x = soma.fk(N, G, hips)
    for side, sgn in body.SIDES:
        other = "Right" if side == "Left" else "Left"
        swing = np.radians(18) * (p[other] - p[side]) * (1 - p["up"])  # arm opposite the stepping leg forward
        body.swing_arm(G, side, swing, np.radians(25) + abs(swing) * 2.0)
    return G, hips


def key(L, R, up, crouch, lean, fwd, w):
    return dict(Left=L, Right=R, up=up, crouch=crouch, lean=lean, fwd=fwd, w=w)


keys = []
for lead in ("Left", "Right"):
    one = dict(Left=1.0, Right=0.0) if lead == "Left" else dict(Left=0.0, Right=1.0)
    trail_down = one  # the trailing leg comes down first, leaving the lead foot on the seat
    stand = key(0, 0, 0, 0, 0, 0, 0)
    step = key(one["Left"], one["Right"], 0.12, 0.4, 1, 1, 0.2)
    top = key(1, 1, 1, 0, 0.1, 0, 1)
    down = key(trail_down["Left"], trail_down["Right"], 0.12, 0.4, 0.8, 1, 0.2)
    keys += [(stand, TIMES[0]), (stand, TIMES[1]), (step, TIMES[2]), (top, TIMES[3]), (top, TIMES[4]),
             (down, TIMES[5])]
keys.append((key(0, 0, 0, 0, 0, 0, 0), 0))
frames = [build(p) for p in body.timeline(keys)]
X = body.save(OUT, N, frames)
