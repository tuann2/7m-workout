"""Hindu push-up: from downward dog (hips high, arms and legs straight) the chest swoops
down close to the floor and forward up into upward dog (hips low, chest up, arms
straight), then the hips push straight back up into downward dog. Hands and feet stay
planted.

Targets measured from the reference: one cycle in about 5.3 s; hip angle from about 95
(downward dog) to about 165 degrees; torso from about 37 degrees head-down to about 47
degrees head-up; elbows down to about 95-120 degrees in the swoop; knees nearly straight.

    python motion_hindu_pushup.py soma_tpose.npy hindu-push-up.npz
"""
import os
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import body  # noqa: E402
import soma  # noqa: E402

I = soma.I
rx, ry = soma.rx, soma.ry
N = np.load(sys.argv[1])
OUT = Path(sys.argv[2])
body.set_tpose(N)


def env(name, default):
    return float(os.environ.get(name, default))


VARIANT = sys.argv[3] if len(sys.argv) > 3 else "hindu"   # or "dog-grasshopper"
TIMES = [int(v) for v in os.environ.get("TIMES", "18,38,33,20,50").split(",")]
# downward dog hold, swoop down, rise into upward dog, hold, push back
A = soma.seg(N, "LeftArm", "LeftForeArm") + soma.seg(N, "LeftForeArm", "LeftHand")
L_LEG = soma.seg(N, "LeftLeg", "LeftShin") + soma.seg(N, "LeftShin", "LeftFoot")
SH_MID = (N[I["LeftArm"]] + N[I["RightArm"]]) / 2
LEG_MID = (N[I["LeftLeg"]] + N[I["RightLeg"]]) / 2
TORSO = np.linalg.norm(SH_MID - LEG_MID)   # hip joints to shoulders
HX = abs(N[I["LeftLeg"], 0])
FOOT = N[I["LeftToeBase"]] - N[I["LeftFoot"]]
HANDS_Z = env("HANDS_Z", 1.25)          # hands ahead of the toes (a long plank)
TOE = np.array([0.0, soma.TOE_Y, 0.0])


def circles(c1, r1, c2, r2, upper=True):
    """Intersection in the (z, y) plane of two circles; the upper or lower solution."""
    d = np.linalg.norm(c2 - c1)
    r1, r2 = min(r1, d + r2 - 1e-6), min(r2, d + r1 - 1e-6)
    a = (r1**2 - r2**2 + d**2) / (2 * d)
    h = np.sqrt(max(r1**2 - a**2, 0.0))
    m = c1 + a * (c2 - c1) / d
    perp = np.array([-(c2 - c1)[1], (c2 - c1)[0]]) / d
    s1, s2 = m + h * perp, m - h * perp
    return s1 if (s1[1] > s2[1]) == upper else s2


def pose_points(kind, foot_pitch):
    """Hips joint and shoulder-midpoint (z, y) for a key pose."""
    Rf = rx(foot_pitch)
    ankle = TOE - Rf @ FOOT
    a2 = np.array([ankle[2], ankle[1]])
    hand = np.array([HANDS_Z, soma.WRIST_Y])
    if kind == "down-dog":
        hip = circles(hand, 0.97 * A + TORSO, a2, 0.985 * L_LEG, upper=True)
        sh = hip + (hand - hip) * TORSO / np.linalg.norm(hand - hip)
    elif kind == "swoop":
        sh = np.array([HANDS_Z - 0.20, 0.40])
        hip = circles(sh, TORSO, a2, 0.985 * L_LEG, upper=True)
    elif kind == "plank":
        sh = hand + np.array([-0.04, 0.97 * A])
        hip = circles(sh, TORSO, a2, 0.99 * L_LEG, upper=False)
    else:  # up-dog
        sh = hand + np.array([-0.06, 0.96 * A])
        hip = circles(sh, TORSO * 0.97, a2, 0.99 * L_LEG, upper=False)
    return hip, sh


def unit(v):
    return v / np.linalg.norm(v)


def build(p):
    hip = np.array([0.0, p["hy"], p["hz"]])
    sh = np.array([0.0, p["sy"], p["sz"]])
    ext = p["ext"]
    G = soma.identity_pose()
    d = soma.unit(sh - hip)
    d = soma.unit(d)
    R = soma.rot_between(np.array([0.0, 1.0, 0.0]), d) @ rx(ext / 2)   # pelvis, before the arch
    soma.setr(G, "Hips", R)
    body.spine(G, flex=-ext, base=R, head=R @ rx(-ext + p["neck"]))
    x0 = soma.fk(N, G, np.zeros(3))
    hips = hip - (x0[I["LeftLeg"]] + x0[I["RightLeg"]]) / 2   # p holds the hip-joint midpoint
    x = soma.fk(N, G, hips)
    for side, sgn in body.SIDES:
        Rf = rx(p["foot"])
        toe = np.array([sgn * HX, soma.TOE_Y, 0.0])
        k = p.get("kl" if side == "Left" else "kr", 0.0)
        if k > 0:
            # Grasshopper: the knee drives under the body toward the other elbow.
            th0 = unit(N[I[f"{side}Shin"]] - N[I[f"{side}Leg"]])
            sh0 = unit(N[I[f"{side}Foot"]] - N[I[f"{side}Shin"]])
            hipj = x[I[f"{side}Leg"]]
            straight = unit(toe - Rf @ FOOT - hipj)
            th = unit((1 - k) * straight + k * unit(np.array([-sgn * 0.42, 0.22, 0.90])))
            sh_ = unit((1 - k) * straight + k * unit(np.array([-sgn * 0.85, 0.36, -0.42])))
            Rs = soma.rot_between(sh0, sh_)
            soma.setr(G, f"{side}Leg", soma.rot_between(th0, th))
            soma.setr(G, f"{side}Shin", Rs)
            from scipy.spatial.transform import Rotation, Slerp
            w = min(1.0, 3 * k)                               # the foot leaves its planted angle gradually
            soma.setr(G, f"{side}Foot", Slerp([0, 1], Rotation.from_matrix([Rf, Rs @ rx(-np.radians(10))]))([w]).as_matrix()[0])
            soma.setr(G, f"{side}ToeBase", Slerp([0, 1], Rotation.from_matrix([np.eye(3), Rs]))([w]).as_matrix()[0])
            continue
        soma.leg_ik(N, G, x, side, toe - Rf @ FOOT, pole=R @ np.array([0.0, 0.0, 1.0]))
        soma.setr(G, f"{side}Foot", Rf)
        soma.setr(G, f"{side}ToeBase", np.eye(3))
        w = np.array([sgn * 0.27, soma.WRIST_Y, HANDS_Z])
        soma.arm_ik(N, G, x, side, w, pole=np.array([sgn * 0.6, 0.2, -0.8]))
        soma.setr(G, f"{side}Hand", ry(-sgn * np.pi / 2))
    return G, hips


def key(kind, ext, neck, foot):
    hip, sh = pose_points(kind, foot)
    return dict(hz=hip[0], hy=hip[1], sz=sh[0], sy=sh[1], ext=ext, neck=neck, foot=foot)


FOOT_DOG = -np.radians(22)    # heels pressed toward the floor in downward dog
FOOT_UP = np.radians(40)      # up on the toes in upward dog
dog = key("down-dog", 0.0, np.radians(5), FOOT_DOG)   # head in line, not hanging below the hands
swoop = key("swoop", np.radians(10), np.radians(-20), np.radians(10))
up = key("up-dog", np.radians(40), np.radians(-30), FOOT_UP)
keys = [(dog, TIMES[0]), (dog, TIMES[1]), (swoop, TIMES[2]), (up, TIMES[3]), (up, TIMES[4]), (dog, 0)]
if VARIANT == "dog-grasshopper":
    plank = key("plank", 0.0, np.radians(15), np.radians(55))
    plank.update(kl=0.0, kr=0.0)
    dog.update(kl=0.0, kr=0.0)
    knee_l = dict(plank, kl=1.0)
    knee_r = dict(plank, kr=1.0)
    keys = [(plank, 12), (plank, 30), (knee_l, 20), (knee_l, 30), (plank, 20), (plank, 40), (dog, 28),
            (dog, 40), (plank, 12), (plank, 30), (knee_r, 20), (knee_r, 30), (plank, 20), (plank, 40), (dog, 28),
            (dog, 40), (plank, 0)]
frames = [build(p) for p in body.timeline(keys)]
X = body.save(OUT, N, frames)
for name, pp in (("dog", dog), ("swoop", swoop), ("up", up)):
    print(name, {k: round(float(v), 3) for k, v in pp.items()})
