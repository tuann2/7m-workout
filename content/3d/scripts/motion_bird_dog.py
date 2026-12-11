"""Bird dog: on hands and knees, one arm reaches forward while the opposite leg extends
back, both level with the back; return and switch.

Targets from the reference: hands under the shoulders, knees under the hips, the back
level; arm and leg in line with the back at full reach; about 5.9 s per side (reach out,
hold, return).

    python motion_bird_dog.py soma_tpose.npy bird-dog.npz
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
rx, ry = soma.rx, soma.ry
unit = soma.unit
N = np.load(sys.argv[1])
OUT = Path(sys.argv[2])
body.set_tpose(N)
TIMES = [int(v) for v in os.environ.get("TIMES", "12,45,60,60").split(",")]  # rest, reach, hold, return

KNEE_Y = 0.055
THIGH = soma.seg(N, "LeftLeg", "LeftShin")
ARM = soma.seg(N, "LeftArm", "LeftForeArm") + soma.seg(N, "LeftForeArm", "LeftHand")
LEG = THIGH + soma.seg(N, "LeftShin", "LeftFoot")
LEG_MID = (N[I["LeftLeg"]] + N[I["RightLeg"]]) / 2
SH_MID = (N[I["LeftArm"]] + N[I["RightArm"]]) / 2
TORSO = np.linalg.norm(SH_MID - LEG_MID)
HIP_Y = KNEE_Y + THIGH * 0.98
SH_Y = soma.WRIST_Y + ARM * 0.97
ALPHA = np.pi / 2 - np.arcsin(np.clip((SH_Y - HIP_Y) / TORSO, -1, 1))   # back from vertical


def build(p):
    R = rx(ALPHA)
    G = np.repeat(R[None], 77, axis=0)
    soma.setr(G, "Neck1", R @ rx(-0.35))
    x0 = soma.fk(N, G, np.zeros(3))
    hips = np.array([0.0, HIP_Y, 0.0]) - (x0[I["LeftLeg"]] + x0[I["RightLeg"]]) / 2
    x = soma.fk(N, G, hips)
    arm_side = "Left" if p["rs"] > 0 else "Right"
    leg_side = "Right" if p["rs"] > 0 else "Left"
    r = p["r"]
    for side, sgn in body.SIDES:
        # Legs: thigh straight down, shin back along the floor, top of the foot down.
        hip = x[I[f"{side}Leg"]]
        knee = np.array([hip[0], KNEE_Y, hip[2]])
        d_kneel = unit(knee - hip)
        back = unit(np.array([0.0, 0.06, -1.0]))
        if side == leg_side and r > 0:
            th = unit((1 - r) * d_kneel + r * back)
            soma.setr(G, f"{side}Leg", soma.rot_between(unit(N[I[f"{side}Shin"]] - N[I[f"{side}Leg"]]), th))
            sh_dir = unit((1 - r) * np.array([0.0, 0.0, -1.0]) + r * back)
            soma.setr(G, f"{side}Shin", soma.rot_between(unit(N[I[f"{side}Foot"]] - N[I[f"{side}Shin"]]), sh_dir))
            foot = Slerp([0, 1], Rotation.from_matrix([rx(np.pi), rx(np.radians(110))]))([r]).as_matrix()[0]
            soma.setr(G, f"{side}Foot", foot)
        else:
            soma.setr(G, f"{side}Leg", soma.rot_between(unit(N[I[f"{side}Shin"]] - N[I[f"{side}Leg"]]), d_kneel))
            soma.setr(G, f"{side}Shin", rx(np.pi / 2))
            soma.setr(G, f"{side}Foot", rx(np.pi))
    x = soma.fk(N, G, hips)
    for side, sgn in body.SIDES:
        S = x[I[f"{side}Arm"]]
        W = np.array([S[0] * 1.05, soma.WRIST_Y, S[2] + 0.02])
        flat = ry(-sgn * np.pi / 2)
        if side == arm_side and r > 0:
            ahead = unit(np.array([sgn * 0.08, 0.12, 1.0]))
            d = unit((1 - r) * unit(W - S) + r * ahead)
            L = np.linalg.norm(W - S) + (0.985 * ARM - np.linalg.norm(W - S)) * r
            tgt = S + L * d
            tgt[1] = max(tgt[1], soma.WRIST_Y + 0.10 * np.sin(np.pi * min(2 * r, 1.0)))
            soma.arm_ik(N, G, x, side, tgt, np.array([sgn * 0.5, 0.2, -1.0]))
            Gt = G.copy()
            _, Rf = body.arm_dir(Gt, side, ahead, palm=np.array([-sgn * 0.7, -1.0, 0.0]))
            hand = Slerp([0, 1], Rotation.from_matrix([flat, Rf]))([r]).as_matrix()[0]
            soma.setr(G, f"{side}Hand", hand)
            body.relax_fingers(G, side, hand, np.radians(6) * r)
        else:
            soma.arm_ik(N, G, x, side, W, np.array([sgn * 0.5, 0.2, -1.0]))
            soma.setr(G, f"{side}Hand", flat)
    return G, hips


keys = []
for rs in (1.0, -1.0):
    rest, out = dict(r=0.0, rs=rs), dict(r=1.0, rs=rs)
    keys += [(rest, TIMES[0]), (rest, TIMES[1]), (out, TIMES[2]), (out, TIMES[3])]
keys.append((dict(r=0.0, rs=1.0), 0))
frames = [build(p) for p in body.timeline(keys)]
n = len(frames)
params = body.timeline(keys)
contacts = {}
for side in ("Left", "Right"):
    contacts[f"{side}Hand"] = [not (p["r"] > 0.05 and (side == "Left") == (p["rs"] > 0)) for p in params]
    contacts[f"{side}Shin"] = [not (p["r"] > 0.05 and (side == "Right") == (p["rs"] > 0)) for p in params]
X = body.save(OUT, N, frames, contacts=contacts)
