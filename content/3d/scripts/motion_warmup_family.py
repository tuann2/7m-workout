"""Warm-up and stretch moves (proposed list in the active plan, not yet in the catalog).

    python motion_warmup_family.py soma_tpose.npy OUT.npz VARIANT

Warm-up: head-rolls, shoulder-rolls, arm-circles, arm-swings, torso-twists, hip-circles,
knee-hugs. Stretch: hamstring-stretch (seated), quad-stretch (left leg, hand on a chair
back), overhead-reach, chest-opener, triceps-stretch (left arm), shoulder-stretch (left
arm across the chest). One-sided moves show the left side; the clip is mirrored for the
right. Each clip is a seamless loop of a few seconds that the player repeats.
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import body  # noqa: E402
import soma  # noqa: E402

I = soma.I
rx, ry, rz = soma.rx, soma.ry, soma.rz
unit = soma.unit
N = np.load(sys.argv[1])
OUT = Path(sys.argv[2])
V = sys.argv[3]
body.set_tpose(N)
D = np.radians
HX = abs(N[I["LeftLeg"], 0])
HIP_Y0 = soma.TOE_Y - N[I["LeftToeBase"], 1]
FOOT = N[I["LeftToeBase"]] - N[I["LeftFoot"]]
ARM = soma.seg(N, "LeftArm", "LeftForeArm") + soma.seg(N, "LeftForeArm", "LeftHand")
LOOP = {"head-rolls": 150, "shoulder-rolls": 90, "arm-circles": 60, "arm-swings": 60, "torso-twists": 80,
        "hip-circles": 120, "knee-hugs": 120, "hamstring-stretch": 150, "quad-stretch": 150,
        "overhead-reach": 150, "chest-opener": 150, "triceps-stretch": 150, "shoulder-stretch": 150}[V]


def stand(G, hips, x, feet_out=1.0):
    """Feet planted under the hips (flat), knees soft; returns updated joints."""
    for side, sgn in body.SIDES:
        toe = np.array([sgn * HX * feet_out, soma.TOE_Y, FOOT[2]])
        soma.leg_ik(N, G, x, side, toe - FOOT, pole=np.array([sgn * 0.05, 0.0, 1.0]))
        soma.setr(G, f"{side}Foot", np.eye(3))
    return soma.fk(N, G, hips)


def hang_arms(G, swing=D(4), elbow=D(12)):
    for side, _ in body.SIDES:
        body.swing_arm(G, side, swing, elbow)


def build(t):
    u = 2 * np.pi * t / LOOP              # one loop = one full cycle
    b = 0.5 - 0.5 * np.cos(u)             # 0 -> 1 -> 0 (breathing in and out of a stretch)
    G = soma.identity_pose()
    hips = np.array([0.0, HIP_Y0 - 0.01, 0.0])
    contacts = {}

    if V == "hamstring-stretch":
        # Sitting, legs straight ahead with the toes up, folding forward toward the feet.
        flex = D(38) + D(14) * b
        soma.setr(G, "Hips", rx(D(20)))                       # the pelvis tips forward first
        body.spine(G, flex=flex - D(20), base=rx(D(20)), head=rx(flex * 0.8))
        for side, sgn in body.SIDES:
            soma.setr(G, f"{side}Leg", rz(sgn * D(4)) @ rx(-np.pi / 2))
        x0 = soma.fk(N, G, np.zeros(3))
        hips = np.array([0.0, 0.075 - x0[I["LeftFoot"], 1], 0.0])   # heels resting on the floor
        x = soma.fk(N, G, hips)
        for side, sgn in body.SIDES:
            ank = x[I[f"{side}Foot"]]
            S = x[I[f"{side}Arm"]]
            tgt = S + unit(ank + np.array([0.0, 0.20, -0.12]) - S) * 0.96 * ARM
            soma.arm_ik(N, G, x, side, tgt, pole=np.array([sgn * 0.6, 0.4, 0.0]))
            hand = body.hand_frame(side, unit(tgt - x[I[f"{side}Arm"]]), np.array([0.0, -1.0, 0.0]))
            soma.setr(G, f"{side}Hand", hand)
            body.relax_fingers(G, side, hand, D(10))
        return G, hips, {"LeftThigh": True, "RightThigh": True, "LeftShoe": True, "RightShoe": True}

    if V == "head-rolls":
        a = D(22)
        soma.setr(G, "Neck1", rx(a * np.cos(u)) @ rz(a * np.sin(u)))
        x = stand(G, hips, soma.fk(N, G, hips))
        hang_arms(G)
    elif V == "shoulder-rolls":
        x = stand(G, hips, soma.fk(N, G, hips))
        for side, sgn in body.SIDES:
            Rs = rx(D(14) * np.sin(u)) @ rz(sgn * D(12) * (0.5 - 0.5 * np.cos(u)))
            soma.setr(G, f"{side}Shoulder", Rs)
            R = Rs @ body.hang(side)
            soma.setr(G, f"{side}Arm", R)
            soma.setr(G, f"{side}ForeArm", rx(-D(10)) @ R)
            body.relax_fingers(G, side, rx(-D(10)) @ R)
    elif V == "arm-circles":
        x = stand(G, hips, soma.fk(N, G, hips), feet_out=1.4)
        for side, sgn in body.SIDES:
            d = np.array([sgn, 0.25 * np.sin(u), 0.25 * np.cos(u)])
            _, Rf = body.arm_dir(G, side, unit(d), palm=np.array([0.0, -1.0, 0.0]), elbow=D(5))
            body.relax_fingers(G, side, Rf, D(6))
    elif V == "arm-swings":
        x = stand(G, hips, soma.fk(N, G, hips), feet_out=1.4)
        k = 0.5 - 0.5 * np.cos(2 * u)        # open 0 -> crossed 1, twice per loop
        top = "Left" if t < LOOP / 2 else "Right"
        for side, sgn in body.SIDES:
            lift = 0.10 if side == top else -0.06
            d = (1 - k) * np.array([sgn, 0.05, -0.15]) + k * np.array([-sgn * 0.75, lift, 0.75])
            _, Rf = body.arm_dir(G, side, unit(d), palm=np.array([0.0, 0.0, 1.0]) * (1 - k)
                                 + np.array([-sgn, 0.0, 0.0]) * k + np.array([0.0, -0.2, 0.0]), elbow=D(8))
            body.relax_fingers(G, side, Rf, D(8))
    elif V == "torso-twists":
        tw = D(40) * np.sin(u)
        body.spine(G, twist=tw, head=ry(tw * 1.1))
        x = stand(G, hips, soma.fk(N, G, hips), feet_out=1.5)
        Rc = G[I["Chest"]]
        chest = x[I["Chest"]]
        for side, sgn in body.SIDES:
            tgt = chest + Rc @ np.array([sgn * 0.06, 0.06, 0.30])
            soma.arm_ik(N, G, x, side, tgt, pole=Rc @ np.array([sgn * 1.0, 0.0, -0.3]))
            body.fist(G, side, G[I[f"{side}Hand"]], D(30))
    elif V == "hip-circles":
        r = 0.07
        hips = np.array([r * np.cos(u), HIP_Y0 - 0.04, r * np.sin(u)])
        pel = rz(-D(7) * np.cos(u)) @ rx(D(7) * np.sin(u))
        soma.setr(G, "Hips", pel)
        body.spine(G, flex=-D(7) * np.sin(u) * 0.0, base=np.eye(3))      # chest stays upright
        x = stand(G, hips, soma.fk(N, G, hips), feet_out=1.4)
        for side, _ in body.SIDES:
            body.hands_on_hips(G, x, side)
    elif V == "knee-hugs":
        k = np.sin(np.pi * ((t % (LOOP // 2)) / (LOOP // 2))) ** 1.5
        lift = "Left" if t < LOOP // 2 else "Right"
        x = soma.fk(N, G, hips)
        x = stand(G, hips, x)
        body.leg_angles(G, lift, D(115) * k, D(125) * k, ankle=D(20) * k)
        x = soma.fk(N, G, hips)
        for side, sgn in body.SIDES:
            if k > 0.05:
                shin = x[I[f"{lift}Shin"]] * 0.45 + x[I[f"{lift}Foot"]] * 0.55
                tgt = shin + np.array([sgn * 0.05, 0.02, 0.07])
                hang = x[I[f"{side}Arm"]] + np.array([0.0, -0.9 * ARM, 0.06])
                soma.arm_ik(N, G, x, side, hang + (tgt - hang) * min(1.0, k * 1.3),
                            pole=np.array([sgn * 1.0, -0.2, -0.3]))
                body.fist(G, side, G[I[f"{side}Hand"]], D(35) * k)
            else:
                body.swing_arm(G, side, D(4), D(12))
        contacts = {f"{'Right' if lift == 'Left' else 'Left'}Shoe": True}
    elif V == "quad-stretch":
        x = soma.fk(N, G, hips)
        x = stand(G, hips, x)
        k = 0.85 + 0.15 * b
        body.leg_angles(G, "Left", -D(8) * k, D(150) * k, ankle=D(40))
        x = soma.fk(N, G, hips)
        ank = x[I["LeftFoot"]]
        soma.arm_ik(N, G, x, "Left", ank + np.array([0.03, 0.02, -0.05]), pole=np.array([0.6, 0.0, -1.0]))
        body.fist(G, "Left", G[I["LeftHand"]], D(40))
        soma.arm_ik(N, G, x, "Right", RAIL, pole=np.array([-0.6, -0.4, -0.6]))
        body.fist(G, "Right", G[I["RightHand"]], D(45))
        contacts = {"RightShoe": True}
    elif V == "overhead-reach":
        sway = D(7) * np.sin(u)
        body.spine(G, side=sway, flex=-D(3))
        x = stand(G, hips, soma.fk(N, G, hips))
        Rc = G[I["Chest"]]
        for side, sgn in body.SIDES:
            d = Rc @ np.array([-sgn * 0.06, 1.0, 0.02])
            _, Rf = body.arm_dir(G, side, unit(d), palm=Rc @ np.array([-sgn, 0.0, 0.0]), elbow=D(3))
            body.relax_fingers(G, side, Rf, D(4))
    elif V == "chest-opener":
        body.spine(G, flex=-D(6) - D(5) * b, head=rx(-D(8) * b))
        x = stand(G, hips, soma.fk(N, G, hips))
        for side, sgn in body.SIDES:
            d = np.array([-sgn * 0.12, -0.80, -0.45 - 0.25 * b])
            _, Rf = body.arm_dir(G, side, unit(d), palm=np.array([-sgn, 0.0, 0.0]), elbow=D(4))
            body.fist(G, side, Rf, D(35))
    elif V == "triceps-stretch":
        x = stand(G, hips, soma.fk(N, G, hips))
        head = x[I["Head"]]
        k = 0.85 + 0.15 * b
        soma.arm_ik(N, G, x, "Left", head + np.array([-0.04, -0.16, -0.12 * k]), pole=np.array([0.2, 1.0, 0.1]))
        body.relax_fingers(G, "Left", G[I["LeftHand"]], D(20))
        x = soma.fk(N, G, hips)
        elbow = x[I["LeftForeArm"]]
        soma.arm_ik(N, G, x, "Right", elbow + np.array([-0.02, 0.03, 0.04]), pole=np.array([-1.0, 0.3, 0.2]))
        body.relax_fingers(G, "Right", G[I["RightHand"]], D(25))
    elif V == "shoulder-stretch":
        x = stand(G, hips, soma.fk(N, G, hips))
        k = 0.85 + 0.15 * b
        d = np.array([-0.85 * k, -0.05, 0.50])
        _, Rf = body.arm_dir(G, "Left", unit(d), palm=np.array([0.0, 0.0, -1.0]), elbow=D(5))
        body.relax_fingers(G, "Left", Rf, D(10))
        x = soma.fk(N, G, hips)
        elbow = x[I["LeftForeArm"]]
        soma.arm_ik(N, G, x, "Right", elbow + np.array([0.02, -0.03, 0.05]), pole=np.array([-0.7, -1.0, 0.0]))
        body.relax_fingers(G, "Right", G[I["RightHand"]], D(25))
    return G, hips, contacts


RAIL = np.array([-0.40, 0.92, 0.05])            # chair back beside the right hand (quad stretch)
out = [build(t) for t in range(LOOP)]
frames = [(g, h) for g, h, _ in out]
names = sorted({k for _, _, c in out for k in c})
contacts = {k: [bool(c.get(k, False)) for _, _, c in out] for k in names} or None
X = body.save(OUT, N, frames, contacts=contacts)
