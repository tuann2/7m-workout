"""Push-up variations from one rigid-plank model.

    python motion_pushup_family.py soma_tpose.npy OUT.npz VARIANT

VARIANT (each tuned against its reference video):
  kneeling              knees on the floor, shins up, hands a little wider
  kneeling-staggered    kneeling, one hand ahead and one back, swapping each rep
  staggered             on the toes, one hand ahead and one back, swapping each rep
  diamond               hands together under the chest, elbows back along the body
  one-leg               one straight leg held off the floor (the other side is the mirror)
  power                 the hands leave the floor at the top of each push
  spiderman             one knee comes out to the elbow on the way down, sides alternate
  grasshopper           one knee drives under the body toward the other elbow, alternate
  decline               feet up on a chair seat (prop)
  chair-assist          hands on a chair seat (prop), body inclined
  advanced-bird-dog     high plank; one arm reaches forward with the opposite leg up, then
                        the other pair
  bird-dog-pushup       a push-up, then the arm-and-leg reach, sides alternating

The body is a rigid plank pivoting on the toes (or knees); the arms reach their planted
hands by two-bone IK; the hips are placed so the support stays on the floor.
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
rx, ry, rz = soma.rx, soma.ry, soma.rz
N = np.load(sys.argv[1])
OUT = Path(sys.argv[2])
VARIANT = sys.argv[3]
body.set_tpose(N)


def env(name, default):
    return float(os.environ.get(name, default))


CFG = dict(knees=False, widen=1.5, stagger=0.0, diamond=False, rep=60, hold=6, reps=2,
           shoulder_bottom=0.25, neck=0.25, pole=(0.8, 0.3, -0.5), lift=0.0, power=0.0,
           knee_side=0.0, knee_under=0.0, feet_y=0.0, hands_y=0.0, reach=False)
CFG.update({
    "kneeling": dict(knees=True, widen=1.6, rep=116, reps=1),
    "kneeling-staggered": dict(knees=True, widen=1.5, stagger=0.13, rep=96),
    "staggered": dict(widen=1.45, stagger=0.13, rep=88),
    "diamond": dict(diamond=True, pole=(0.25, 0.35, -1.0), rep=101, reps=1, shoulder_bottom=0.29),
    "one-leg": dict(lift=np.radians(16), rep=79, reps=1),
    "power": dict(power=0.07, rep=64, reps=1),
    "spiderman": dict(knee_side=1.0, rep=81),
    "grasshopper": dict(knee_under=1.0, rep=93),
    "decline": dict(feet_y=0.45, rep=90, reps=1),
    "advanced-bird-dog": dict(lift=np.radians(18), reach=True, rep=0),
    "bird-dog-pushup": dict(lift=np.radians(18), reach=True, rep=84),
    "chair-assist": dict(hands_y=0.45, rep=84, reps=1, shoulder_bottom=0.27 + 0.45),
}[VARIANT])
C = CFG
KNEE_Y = 0.055                      # knee joint over the floor kneeling
unit = soma.unit
A_UP, A_LO = soma.seg(N, "LeftArm", "LeftForeArm"), soma.seg(N, "LeftForeArm", "LeftHand")


def body_pose(alpha, p):
    """Rigid plank tilted alpha from vertical about its support, with leg actions."""
    R = rx(alpha)
    G = np.repeat(R[None], 77, axis=0)
    soma.setr(G, "Neck1", R @ rx(-C["neck"]))
    for side, sgn in body.SIDES:
        if C["knees"]:
            # Kneeling: thighs in the body line, shins up behind, ankles crossed a little.
            soma.setr(G, f"{side}Shin", rx(np.radians(118)) @ rz(sgn * np.radians(6)))
            soma.setr(G, f"{side}Foot", rx(np.radians(150)))
        else:
            soma.setr(G, f"{side}ToeBase", np.eye(3))
        a = p.get(side, 0.0)                # this leg's action, 0..1
        if a <= 0:
            continue
        if C["lift"]:
            soma.setr(G, f"{side}Leg", R @ rx(C["lift"] * a))
            soma.setr(G, f"{side}Foot", R @ rx(C["lift"] * a + np.radians(20) * a))
            Rt = R @ rx(C["lift"] * a + np.radians(20) * a)
            soma.setr(G, f"{side}ToeBase", Slerp([0, 1], Rotation.from_matrix([np.eye(3), Rt]))([min(1.0, a * 3)]).as_matrix()[0])
        if C["knee_side"] or C["knee_under"]:
            # Thigh and shin directions in the world, blended from the plank line: the
            # spiderman knee goes out to the elbow above the floor, the grasshopper knee
            # under the body toward the other elbow, foot trailing out.
            if C["knee_side"]:
                th1, sh1 = (sgn * 0.78, 0.14, 0.62), (sgn * 0.15, 0.30, -0.95)
            else:
                th1, sh1 = (-sgn * 0.42, 0.12, 0.90), (-sgn * 0.85, 0.32, -0.42)
            th0 = R @ unit(N[I[f"{side}Shin"]] - N[I[f"{side}Leg"]])
            sh0 = R @ unit(N[I[f"{side}Foot"]] - N[I[f"{side}Shin"]])
            th = unit((1 - a) * th0 + a * unit(np.array(th1)))
            sh = unit((1 - a) * sh0 + a * unit(np.array(sh1)))
            Rt = soma.rot_between(unit(N[I[f"{side}Shin"]] - N[I[f"{side}Leg"]]), th)
            Rs = soma.rot_between(unit(N[I[f"{side}Foot"]] - N[I[f"{side}Shin"]]), sh)
            soma.setr(G, f"{side}Leg", Rt)
            soma.setr(G, f"{side}Shin", Rs)
            soma.setr(G, f"{side}Foot", Slerp([0, 1], Rotation.from_matrix([R, Rs @ rx(-np.radians(10))]))([min(1.0, a * 3)]).as_matrix()[0])
            # The toes leave their bent, planted position gradually.
            soma.setr(G, f"{side}ToeBase", Slerp([0, 1], Rotation.from_matrix([np.eye(3), Rs]))([min(1.0, a * 3)]).as_matrix()[0])
    x = soma.fk(N, G, np.zeros(3))
    if C["knees"]:
        mid = (x[I["LeftShin"]] + x[I["RightShin"]]) / 2
        return G, np.array([-mid[0], KNEE_Y - mid[1], -mid[2]])
    # On the toes: the planted toes stay where they are with both feet down.
    planted = [s for s, _ in body.SIDES if p.get(s, 0.0) <= 0] or ["Left", "Right"]
    ref = {s: soma.fk(N, *body_pose_plain(alpha))[I[f"{s}ToeBase"]] for s in planted}
    t = np.mean([x[I[f"{s}ToeBase"]] for s in planted], axis=0)
    t0 = np.mean([ref[s] for s in planted], axis=0)
    return G, t0 - t + np.array([0.0, 0.0, 0.0])


def body_pose_plain(alpha):
    R = rx(alpha)
    G = np.repeat(R[None], 77, axis=0)
    for side, _ in body.SIDES:
        soma.setr(G, f"{side}ToeBase", np.eye(3))
    x = soma.fk(N, G, np.zeros(3))
    mid = (x[I["LeftToeBase"]] + x[I["RightToeBase"]]) / 2
    return G, np.array([-mid[0], soma.TOE_Y + C["feet_y"] - mid[1], -mid[2]])


def shoulders(alpha):
    G, h = body_pose(alpha, {})
    x = soma.fk(N, G, h)
    return x[I["LeftArm"]], x[I["RightArm"]]


def solve(f, lo, hi):
    for _ in range(60):
        m = (lo + hi) / 2
        lo, hi = (lo, m) if f(lo) * f(m) <= 0 else (m, hi)
    return (lo + hi) / 2


def wrists(alpha, hl=1.0, hr=-1.0):
    ls, rs = shoulders(alpha)
    out = {}
    for side, sgn, s in (("Left", 1.0, ls), ("Right", -1.0, rs)):
        if C["diamond"]:
            x0, z0 = sgn * 0.05, s[2] - 0.10
        else:
            x0, z0 = s[0] * C["widen"], s[2]
        z0 += C["stagger"] * (hl if side == "Left" else hr)
        out[side] = np.array([x0, soma.WRIST_Y + C["hands_y"], z0])
    return out


def gap_top(a):
    ls, _ = shoulders(a)
    return np.linalg.norm(ls - wrists(a)["Left"]) - 0.985 * (A_UP + A_LO)


lo_a = np.radians(5) if C["hands_y"] else np.radians(30)
ALPHA_TOP = solve(gap_top, lo_a, np.radians(85))
ALPHA_BOTTOM = solve(lambda a: shoulders(a)[0][1] - C["shoulder_bottom"] - C["feet_y"] * 0.0, ALPHA_TOP, np.radians(95))


def build(p):
    W = wrists(ALPHA_TOP, p["hl"], p["hr"])
    alpha = ALPHA_TOP + (ALPHA_BOTTOM - ALPHA_TOP) * p["down"]
    alpha -= np.radians(6) * p["air"]                 # power: the push lifts the chest
    G, hips = body_pose(alpha, p)
    x = soma.fk(N, G, hips)
    for side, sgn in body.SIDES:
        r = p["ra"] if (side == "Left") == (p["rs"] > 0) else 0.0
        if r > 0:
            # Reaching arm: the wrist leaves the floor along an arc to straight ahead.
            S = x[I[f"{side}Arm"]]
            d0 = W[side] - S
            ahead = unit(np.array([sgn * 0.12, 0.20, 1.0]))
            d = unit((1 - r) * unit(d0) + r * ahead)
            L = np.linalg.norm(d0) + (0.985 * (A_UP + A_LO) - np.linalg.norm(d0)) * r
            tgt = S + L * d
            tgt[1] = max(tgt[1], soma.WRIST_Y + 0.10 * np.sin(np.pi * min(r * 2, 1.0)))
            soma.arm_ik(N, G, x, side, tgt, np.array([C["pole"][0] * sgn, C["pole"][1], C["pole"][2]]))
            Gt = G.copy()
            _, Rf = body.arm_dir(Gt, side, ahead, palm=np.array([-sgn * 0.6, -1.0, 0.0]))
            flat = ry(-sgn * np.pi / 2)
            hand = Slerp([0, 1], Rotation.from_matrix([flat, Rf]))([r]).as_matrix()[0]
            soma.setr(G, f"{side}Hand", hand)
            body.relax_fingers(G, side, hand, np.radians(6) * r)
            continue
        step = p["ll"] if side == "Left" else p["lr"]       # a hand stepping to its new place
        target = W[side] + np.array([0.0, C["power"] * p["air"] + 0.06 * step, 0.0])
        soma.arm_ik(N, G, x, side, target, np.array([C["pole"][0] * sgn, C["pole"][1], C["pole"][2]]))
        hand = ry(-sgn * (np.pi / 2 - (np.radians(35) if C["diamond"] else 0.0)))
        soma.setr(G, f"{side}Hand", hand)
        if p["air"] > 0:
            body.relax_fingers(G, side, hand, np.radians(10) * p["air"])
    return G, hips


def k(down, rep, air=0.0, left=0.0, right=0.0, hl=None, hr=None, ll=0.0, lr=0.0, ra=0.0, rs=1.0):
    if hl is None:
        hl, hr = (1.0, -1.0) if rep < 0.5 else (-1.0, 1.0)
    return dict(down=down, rep=rep, air=air, Left=left, Right=right, hl=hl, hr=hr, ll=ll, lr=lr, ra=ra, rs=rs)


rep, hold = int(C["rep"]), int(C["hold"])
down_n = (rep - hold) // 2
up_n = rep - hold - down_n
keys = []
for r in range(int(C["reps"])):
    rr = 0.0 if r == 0 else 1.0
    act = dict(left=1.0) if r == 0 else dict(right=1.0)
    if C["reach"]:
        # Left arm with the right leg, then right arm with the left leg (rs is the arm side).
        rs = 1.0 if r == 0 else -1.0
        legs = dict(right=1.0) if rs > 0 else dict(left=1.0)
        reach = k(0, rr, ra=1.0, rs=rs, **legs)
        still = k(0, rr, rs=rs)
        if rep:
            keys += [(still, hold), (still, down_n), (k(1, rr, rs=rs), up_n)]
        keys += [(still, 6), (still, 30), (reach, 36), (reach, 30)] if rep else [(still, 12), (still, 45), (reach, 60), (reach, 45)]
    elif VARIANT == "one-leg":
        act = dict(left=1.0)                         # one side; the clip is mirrored for the other
        keys += [(k(0, rr, **act), hold), (k(0, rr, **act), down_n), (k(1, rr, **act), up_n)]
    elif VARIANT in ("spiderman", "grasshopper"):
        keys += [(k(0, rr), hold), (k(0, rr), down_n), (k(1, rr, **act), up_n)]
    elif VARIANT == "power":
        keys += [(k(0, rr), hold), (k(0, rr), down_n), (k(1, rr), up_n // 2), (k(0, rr, air=1.0), up_n - up_n // 2)]
    elif C["stagger"]:
        # Push-up, then walk the hands one at a time to the other stagger.
        a, b = (1.0, -1.0) if r == 0 else (-1.0, 1.0)
        keys += [(k(0, rr), hold), (k(0, rr), down_n), (k(1, rr), up_n),
                 (k(0, rr, hl=a, hr=b), 8), (k(0, rr, hl=0.0, hr=b, ll=1.0), 8), (k(0, rr, hl=-a, hr=b), 8),
                 (k(0, rr, hl=-a, hr=0.0, lr=1.0), 8)]
    else:
        keys += [(k(0, rr), hold), (k(0, rr), down_n), (k(1, rr), up_n)]
keys.append((keys[0][0], 0))
frames = [build(p) for p in body.timeline(keys)]
n = len(frames)
contacts = None
if C["knees"]:
    contacts = {"LeftShin": [True] * n, "RightShin": [True] * n}
X = body.save(OUT, N, frames, contacts=contacts)
