"""High knees: running in place, knees driven to hip height, arms pumping opposite.

Targets measured from the reference: about 0.44 s per knee drive; the driving thigh comes
up to about horizontal (hip angle about 90 degrees) with the knee bent about 65-80
degrees; the torso leans about 10 degrees forward; elbows about 100-110 degrees, the
arm opposite the driving knee forward; on the balls of the feet with a small hop at
each change of leg.

    python motion_high_knees.py soma_tpose.npy high-knees.npz
"""
import os
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import soma  # noqa: E402

I = soma.I
rx, ry, rz = soma.rx, soma.ry, soma.rz
N = np.load(sys.argv[1])
OUT = Path(sys.argv[2])


def env(name, default):
    return float(os.environ.get(name, default))


DRIVE = int(env("DRIVE", 13))                  # frames per knee drive (0.43 s)
CYCLES = int(env("CYCLES", 2))                 # left + right drives per cycle
HIP_FLEX = np.radians(env("HIP_FLEX", 82))     # driving thigh from hanging at the top
KNEE = np.radians(env("KNEE", 105))            # knee bend of the driving leg at the top
STANCE_KNEE = np.radians(env("STANCE_KNEE", 14))
LEAN = np.radians(env("LEAN", 18))             # spine tilt; measures about 9 degrees shoulders over hips
SWING = np.radians(env("SWING", 38))           # upper arm swing, forward and back
ELBOW = np.radians(env("ELBOW", 78))           # elbow bend (100 degrees interior)
HEEL = np.radians(env("HEEL", 18))             # stance heel raised (on the ball of the foot)
POINT = np.radians(env("POINT", 30))           # toes of the driving foot point down
HOP = env("HOP", 0.035)                        # hop height at each change of leg
CURL = np.radians(env("CURL", 14))


def pose(t):
    u = (t % DRIVE) / DRIVE                    # 0..1 within this drive
    drive_left = (t // DRIVE) % 2 == 0
    lift = np.sin(np.pi * u) ** 1.4            # 0 -> 1 -> 0 over the drive
    G = soma.identity_pose()
    # Torso leans forward; the head stays level.
    soma.setr(G, "Spine1", rx(LEAN))
    soma.setr(G, "Head", np.eye(3))
    for side, sgn in (("Left", 1.0), ("Right", -1.0)):
        driving = (side == "Left") == drive_left
        if driving:
            th, kn = HIP_FLEX * lift, KNEE * lift
            soma.setr(G, f"{side}Leg", rx(-th))
            soma.setr(G, f"{side}Shin", rx(-th + kn))
            soma.setr(G, f"{side}Foot", rx(-th + kn + POINT * lift))
            arm = -SWING * lift                # same-side arm goes back
        else:
            b = STANCE_KNEE * (0.6 + 0.4 * lift)
            soma.setr(G, f"{side}Leg", rx(-b / 2))
            soma.setr(G, f"{side}Shin", rx(b / 2))
            soma.setr(G, f"{side}Foot", rx(HEEL * (0.5 + 0.5 * lift)))
            arm = SWING * lift                 # opposite arm forward
        # Arms hang palm-in (rz -90 from the T-pose), swing about the shoulder's side axis;
        # the elbow bends forward, the way its hinge goes with the palm in.
        hang = rz(-sgn * np.pi / 2)
        el = ELBOW * (0.85 + 0.15 * abs(arm) / SWING)
        soma.setr(G, f"{side}Arm", rx(-arm) @ hang)
        soma.setr(G, f"{side}ForeArm", rx(-arm - el) @ hang)
        for finger in ("Index", "Middle", "Ring", "Pinky"):
            for j, c in ((2, 1.0), (3, 2.2), (4, 3.0)):
                soma.setr(G, f"{side}Hand{finger}{j}", rx(-arm - el) @ hang @ rz(-sgn * CURL * c))
    x = soma.fk(N, G, np.zeros(3))
    low = min(x[I["LeftToeBase"], 1], x[I["RightToeBase"], 1])
    hop = HOP * np.exp(-((min(u, 1 - u)) / 0.12) ** 2)  # off the floor around the change of leg
    return G, np.array([0.0, soma.TOE_Y - low + hop, 0.0])


poses = [pose(t) for t in range(DRIVE * 2 * CYCLES)]
X = soma.save(OUT, N, poses)
soma.report(X)
print("wrote", OUT)
