"""Floor exercises lying or sitting, from one body model.

    python motion_floor_family.py soma_tpose.npy OUT.npz VARIANT

VARIANT (each tuned against its reference video; tempo from it):
  superman            face down, arms overhead; chest, arms and legs lift and lower
  swimmer             face down and lifted; opposite arm and leg flutter
  bicycle-crunch      on the back, hands behind the head; elbow toward the opposite knee
                      while the legs pedal
  scissor-kicks       on the back, hands under the hips; straight legs scissor up and down
  windscreen-wipers   on the back, arms out; straight legs up, lowered side to side
  reverse-crunch-hug  sitting balanced on the hips; lean back with legs long, then curl
                      in and hug the knees
  v-sit-twist         sitting leaned back, feet down, hands together; the torso turns
                      side to side
  one-leg-bridge      on the back, one foot down, the other leg up; the hips lift and lower
                      (the other side is the mirror)
  reverse-plank       face up on straight arms and heels, body straight, held

SOMA space: Y up, head toward +Z.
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
unit = soma.unit
N = np.load(sys.argv[1])
OUT = Path(sys.argv[2])
V = sys.argv[3]
body.set_tpose(N)
SUP, PRO = body.SUPINE, body.PRONE
D = np.radians
A_UP, A_LO = soma.seg(N, "LeftArm", "LeftForeArm"), soma.seg(N, "LeftForeArm", "LeftHand")
ARM = A_UP + A_LO
LEG = soma.seg(N, "LeftLeg", "LeftShin") + soma.seg(N, "LeftShin", "LeftFoot")
L1, L2 = soma.seg(N, "LeftLeg", "LeftShin"), soma.seg(N, "LeftShin", "LeftFoot")
ANKLE_Y = N[I["LeftFoot"], 1] - N[I["LeftToeBase"], 1] + soma.TOE_Y


def place(G, joint_mid, target):
    """Hips position putting the midpoint of the joints in `joint_mid` at `target`."""
    x = soma.fk(N, G, np.zeros(3))
    return np.asarray(target, float) - np.mean([x[I[j]] for j in joint_mid], axis=0)


def torso(G, R, flex=0.0, twist=0.0, head=0.0):
    """Pelvis rotation R, spine flexion/twist spread up the back, head flexed by `head`."""
    soma.setr(G, "Hips", R)
    acc_f, acc_t = 0.0, 0.0
    for name, w in (("Spine1", 0.3), ("Spine2", 0.35), ("Chest", 0.35)):
        acc_f += w * flex
        acc_t += w * twist
        soma.setr(G, name, R @ ry(acc_t) @ rx(acc_f))
    soma.setr(G, "Neck1", R @ ry(acc_t) @ rx(acc_f + head))


def legs(G, R, side, hip, knee, abd=0.0, ankle=0.0):
    body.leg_angles(G, side, hip, knee, abduct=abd, ankle=ankle, base=R)


def arm_world(G, side, d, palm, elbow=0.0, curl=D(8)):
    _, Rf = body.arm_dir(G, side, unit(np.asarray(d, float)), palm=np.asarray(palm, float), elbow=elbow)
    body.relax_fingers(G, side, Rf, curl)


def hands_behind_head(G, x, side, Rc, out=1.0):
    sgn = 1.0 if side == "Left" else -1.0
    head = x[I["Head"]]
    tgt = head + Rc @ np.array([sgn * 0.07, 0.02, -0.08])
    soma.arm_ik(N, G, x, side, tgt, pole=Rc @ np.array([sgn * 1.0, 0.3 * out, 0.2]))
    body.relax_fingers(G, side, G[I[f"{side}Hand"]], D(25))


def build(p, arms=True):
    G = soma.identity_pose()
    contacts = {}
    if V in ("superman", "swimmer"):
        R = PRO
        torso(G, R, flex=-p["e"], head=-D(10))
        for side, sgn in body.SIDES:
            a = p.get("la", 0.0) if side == "Left" else p.get("ra", 0.0)
            legs(G, R, side, -p["l"] - (a if V == "swimmer" else 0.0), 0.0, abd=D(6), ankle=D(40))
        hips = np.array([0.0, 0.11, 0.0])
        x = soma.fk(N, G, hips)
        Rc = G[I["Chest"]]
        for side, sgn in body.SIDES:
            a = p.get("ra", 0.0) if side == "Left" else p.get("la", 0.0)  # opposite arm with each leg
            lift = p["e"] * 0.6 + (a if V == "swimmer" else 0.0)
            d = Rc @ np.array([sgn * 0.28, 1.0, -np.tan(lift)])
            arm_world(G, side, d, Rc @ np.array([0.0, 0.0, 1.0]))
        contacts = {"Pelvis": True}
    elif V in ("bicycle-crunch", "scissor-kicks", "windscreen-wipers", "one-leg-bridge"):
        roll = p.get("roll", 0.0)
        R = rz(roll) @ SUP if V == "windscreen-wipers" else SUP
        if V == "one-leg-bridge":
            R = rx(p["b"]) @ SUP                                   # hips up, pivoting on the shoulders
        torso(G, R, flex=p.get("f", 0.0), twist=p.get("t", 0.0), head=p.get("h", 0.0))
        if V == "windscreen-wipers":
            # The chest stays flat: the twist is in the lower back.
            for name, w in (("Spine1", 0.35), ("Spine2", 0.75), ("Chest", 1.0), ("Neck1", 1.0)):
                soma.setr(G, name, rz(roll * (1 - w)) @ SUP)
        for side, sgn in body.SIDES:
            if V == "bicycle-crunch":
                k = p["k"] if side == "Left" else 1 - p["k"]       # 1: knee in, 0: leg long
                legs(G, R, side, D(35) + D(70) * k, D(15) + D(85) * k, ankle=D(10))
            elif V == "scissor-kicks":
                k = p["k"] if side == "Left" else 1 - p["k"]
                legs(G, R, side, D(22) + D(30) * k, D(4), ankle=D(25))
            elif V == "windscreen-wipers":
                legs(G, R, side, D(88), D(3), abd=D(-3), ankle=D(15))
        if V == "one-leg-bridge":
            sh = np.array([0.0, 0.14, 0.42])
            hips = place(G, ("LeftArm", "RightArm"), sh)
        else:
            hips = np.array([0.0, 0.10, 0.0])
        x = soma.fk(N, G, hips)
        Rc = G[I["Chest"]]
        if V == "one-leg-bridge":
            free = "Left"
            for side, sgn in body.SIDES:
                hipj = x[I[f"{side}Leg"]]
                if side == free:
                    d = unit(R @ soma.rx(-D(60)) @ np.array([0.0, -1.0, 0.0]))
                    soma.setr(G, f"{side}Leg", soma.rot_between(unit(N[I["LeftShin"]] - N[I["LeftLeg"]]), d))
                    soma.setr(G, f"{side}Foot", G[I[f"{side}Leg"]] @ rx(D(20)))
                else:
                    ankle = np.array([sgn * 0.10, ANKLE_Y, p["az"]])
                    soma.leg_ik(N, G, x, side, ankle, pole=np.array([0.0, 1.0, -0.3]))
                    soma.setr(G, f"{side}Foot", ry(np.pi))
            for side, sgn in body.SIDES:
                arm_world(G, side, np.array([-sgn * 0.25, -0.05, -1.0]), np.array([0.0, -1.0, 0.0]))
            contacts = {"Back": True, "RightShoe": True}
        elif V == "bicycle-crunch":
            for side, _ in body.SIDES:
                hands_behind_head(G, x, side, Rc)
            contacts = {"Pelvis": True}
        elif V == "scissor-kicks":
            for side, sgn in body.SIDES:
                arm_world(G, side, np.array([-sgn * 0.18, -0.12, -1.0]), np.array([0.0, -1.0, 0.0]))
            contacts = {"Pelvis": True, "Back": True}
        else:
            for side, sgn in body.SIDES:
                arm_world(G, side, np.array([-sgn * 1.0, -0.02, 0.15]), np.array([0.0, -1.0, 0.0]))
            contacts = {"Back": True, "LeftHand": True, "RightHand": True}
    elif V in ("reverse-crunch-hug", "v-sit-twist"):
        R = rx(-p["lean"]) @ SUP                                    # torso raised from lying
        torso(G, R, flex=p.get("f", 0.0), twist=p.get("t", 0.0), head=D(10))
        hips = np.array([0.0, 0.10, 0.0])
        x = soma.fk(N, G, hips)
        for side, sgn in body.SIDES:
            if V == "reverse-crunch-hug":
                legs(G, R, side, p["hf"], p["kn"], abd=D(4), ankle=D(15))
            else:
                hipj = x[I[f"{side}Leg"]]
                D2 = np.sqrt(L1**2 + L2**2 - 2 * L1 * L2 * np.cos(D(80)))
                dy = hipj[1] - ANKLE_Y
                ankle = np.array([sgn * 0.11, ANKLE_Y, hipj[2] - np.sqrt(max(D2**2 - dy**2, 0))])
                soma.leg_ik(N, G, x, side, ankle, pole=np.array([0.0, 1.0, -0.3]))
                soma.setr(G, f"{side}Foot", ry(np.pi) @ rx(-D(20)))
        x = soma.fk(N, G, hips)
        Rc = G[I["Chest"]]
        if V == "reverse-crunch-hug":
            h = p["hug"]
            for side, sgn in body.SIDES:
                if h > 0.5:
                    shin = (x[I[f"{side}Shin"]] + x[I[f"{side}Foot"]]) / 2
                    soma.arm_ik(N, G, x, side, shin + np.array([sgn * -0.02, 0.06, 0.0]),
                                pole=np.array([sgn * 1.0, 0.2, 0.3]))
                    body.relax_fingers(G, side, G[I[f"{side}Hand"]], D(35))
                else:
                    arm_world(G, side, np.array([-sgn * 0.5, -0.25, -0.4]), np.array([0.0, -1.0, 0.0]),
                              elbow=D(10))
            contacts = {"Pelvis": True}
        else:
            chest = x[I["Chest"]]
            tgt = chest + Rc @ np.array([0.0, -0.02, 0.32])
            for side, sgn in body.SIDES:
                soma.arm_ik(N, G, x, side, tgt + Rc @ np.array([sgn * 0.03, 0.0, 0.0]),
                            pole=Rc @ np.array([sgn * 1.0, -0.6, 0.0]))
                body.fist(G, side, G[I[f"{side}Hand"]], D(30))
            contacts = {"Pelvis": True, "LeftShoe": True, "RightShoe": True}
    elif V == "reverse-plank":
        R = rx(-p["tilt"]) @ SUP
        torso(G, R, flex=-D(4), head=-D(25) + p["br"])
        for side, sgn in body.SIDES:
            soma.setr(G, f"{side}Foot", R @ rx(D(25)))
        hips = place(G, ("LeftFoot", "RightFoot"), np.array([0.0, 0.07, -0.0]))
        x = soma.fk(N, G, hips)
        for side, sgn in body.SIDES:
            if not arms:
                break
            S = x[I[f"{side}Arm"]]
            soma.arm_ik(N, G, x, side, np.array([S[0] * 1.05, soma.WRIST_Y, S[2] - 0.03]),
                        pole=np.array([sgn * 0.3, 0.0, 1.0]))
            soma.setr(G, f"{side}Hand", ry(sgn * np.pi / 2))
        contacts = {"LeftShoe": True, "RightShoe": True, "LeftHand": True, "RightHand": True}
    return G, hips, contacts


def keys_for(v):
    if v == "superman":
        lo, hi = dict(e=D(10), l=D(8)), dict(e=D(24), l=D(16))
        return [(lo, 30), (hi, 54), (hi, 30), (lo, 54), (lo, 0)]
    if v == "swimmer":
        a = dict(e=D(16), l=D(10), la=D(14), ra=-D(6))
        b = dict(e=D(16), l=D(10), la=-D(6), ra=D(14))
        return [(a, 32), (b, 32), (a, 32), (b, 32), (a, 0)]
    if v == "bicycle-crunch":
        a = dict(f=D(38), t=-D(32), h=D(30), k=1.0)       # left knee in, turned to it
        b = dict(f=D(38), t=D(32), h=D(30), k=0.0)
        return [(a, 33), (b, 33), (a, 0)]
    if v == "scissor-kicks":
        a, b = dict(f=D(12), h=D(18), k=1.0), dict(f=D(12), h=D(18), k=0.0)
        return [(a, 20), (b, 20), (a, 20), (b, 20), (a, 0)]
    if v == "windscreen-wipers":
        c, l, r = dict(roll=0.0), dict(roll=D(65)), dict(roll=-D(65))
        return [(c, 54), (l, 20), (l, 54), (c, 54), (r, 20), (r, 54), (c, 0)]
    if v == "reverse-crunch-hug":
        o = dict(lean=D(38), f=D(0), hf=D(60), kn=D(30), hug=0.0)
        c = dict(lean=D(62), f=D(20), hf=D(128), kn=D(118), hug=1.0)
        return [(o, 40), (c, 12), (c, 34), (o, 0)]
    if v == "v-sit-twist":
        a, b = dict(lean=D(50), f=D(12), t=D(38)), dict(lean=D(50), f=D(12), t=-D(38))
        return [(a, 52), (b, 52), (a, 0)]
    if v == "one-leg-bridge":
        # Foot close to the hips (knee about 90 degrees when up): further away the leg ran
        # out of reach as the hips rose and the foot left the floor.
        lo = dict(b=D(0), az=-0.33, ankle=0.0, h=D(10))
        hi = dict(b=D(22), az=-0.33, ankle=0.0, h=D(32))   # chin in, so the head stays above the back
        return [(lo, 10), (lo, 24), (hi, 6), (hi, 25), (lo, 0)]
    if v == "reverse-plank":
        # Body angle where the shoulders sit a straight arm above the wrists.
        lo, hi = 0.0, D(60)
        for _ in range(50):
            m = (lo + hi) / 2
            G, h, _c = build(dict(tilt=m, br=0.0), arms=False)
            if soma.fk(N, G, h)[I["LeftArm"], 1] < soma.WRIST_Y + 0.975 * ARM:
                lo = m
            else:
                hi = m
        t = (lo + hi) / 2
        print(f"reverse plank body angle {np.degrees(t):.1f} deg")
        return [(dict(tilt=t, br=0.0), 65), (dict(tilt=t, br=D(3)), 65), (dict(tilt=t, br=0.0), 0)]
    raise SystemExit(f"unknown variant {v}")


params = body.timeline(keys_for(V))
out = [build(p) for p in params]
frames = [(g, h) for g, h, _ in out]
names = sorted({k for _, _, c in out for k in c})
contacts = {k: [bool(c.get(k, False)) for _, _, c in out] for k in names}
X = body.save(OUT, N, frames, contacts=contacts)
