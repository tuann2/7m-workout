"""Standing leg exercises from one stance model.

    python motion_legs_family.py soma_tpose.npy OUT.npz VARIANT

Each frame gives both feet (toe position, lift, heel pitch), the hips (drop, shift,
forward hinge of the trunk, twist) and an arm style; the legs reach their feet by
two-bone IK. Key poses and tempo per variant follow the reference videos; one-sided
variants show the left leg working (the clip is mirrored for the other side).

VARIANTS: one-leg-squat, one-leg-squat-touch, one-leg-power-squat, one-leg-squat-hops,
one-leg-deadlift, side-lunge, reverse-lunge, reverse-lunge-knee-lift, lunge-rotation,
lunge-touch-kick, plyo-split-squat, power-squat, chair-split-squat, chair-assist-squat,
chair-assist-split-squat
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
D = np.radians
HX = abs(N[I["LeftLeg"], 0])
FOOT = N[I["LeftToeBase"]] - N[I["LeftFoot"]]             # ankle -> ball of the foot
HIP_Y0 = soma.TOE_Y - N[I["LeftToeBase"], 1]               # hips height standing
ARM = soma.seg(N, "LeftArm", "LeftForeArm") + soma.seg(N, "LeftForeArm", "LeftHand")
SEAT = 0.45

BASE = dict(lz=0.0, ly=0.0, lp=0.0, lx=0.0, rz_=0.0, ry_=0.0, rp=0.0, rx_=0.0,
            hy=0.0, hz=0.0, hx=0.0, tilt=0.0, twist=0.0, yaw=0.0,
            sw=0.0, el=D(15), ab=0.0, up=0.0, touch=0.0, kick=0.0, asw=0.0, pl=0.0, pr=0.0, hand=0.0,
            ph=0.0)


def P(**kw):
    d = dict(BASE)
    d.update(kw)
    return d


def foot_target(side, p):
    """Ankle target and foot rotation from the toe position, lift and heel pitch."""
    sgn = 1.0 if side == "Left" else -1.0
    k = "l" if side == "Left" else "r"
    z = p[f"{k}z"] if k == "l" else p["rz_"]
    y = p[f"{k}y"] if k == "l" else p["ry_"]
    pitch = p[f"{k}p"]
    xo = p["lx"] if k == "l" else p["rx_"]
    toe = np.array([sgn * HX + xo, soma.TOE_Y + y, z + FOOT[2]])
    Rf = rx(pitch)
    return toe - Rf @ FOOT, Rf


def build(p):
    G = soma.identity_pose()
    Rt = ry(p["yaw"]) @ rx(p["tilt"])
    soma.setr(G, "Hips", Rt)
    body.spine(G, flex=0.0, twist=p["twist"], base=Rt, head=ry(p["yaw"] + p["twist"]) @ rx(p["tilt"] * 0.4))
    hips = np.array([p["hx"], HIP_Y0 + p["hy"], p["hz"]])
    x = soma.fk(N, G, hips)
    for side, sgn in body.SIDES:
        ankle, Rf = foot_target(side, p)
        pole = np.array([sgn * 0.05, 0.0, 1.0])
        if V == "side-lunge":
            pole = np.array([sgn * 0.3, 0.0, 1.0])
        soma.leg_ik(N, G, x, side, ankle, pole=pole)
        soma.setr(G, f"{side}Foot", Rf)
        soma.setr(G, f"{side}ToeBase", rx(min(p["lp" if side == "Left" else "rp"], D(60)) * 0.0))
    x = soma.fk(N, G, hips)
    arms(G, x, p)
    return G, hips


def arms(G, x, p):
    style = ARMS[V]
    for side, sgn in body.SIDES:
        if style == "hips":
            body.hands_on_hips(G, x, side)
        elif style == "touch" and p["touch"] > 0 and side == "Right":
            # The right hand reaches down toward the floor beside the standing foot.
            S = x[I["RightArm"]]
            # Fingertips to the floor: the wrist stays about a hand's length above it.
            floor = np.array([x[I["LeftFoot"], 0] - 0.10, 0.17, x[I["LeftFoot"], 2] + 0.15])
            hang = S + np.array([0.0, -0.95 * ARM, 0.05])
            soma.arm_ik(N, G, x, side, (1 - p["touch"]) * hang + p["touch"] * floor, pole=np.array([-0.3, 0.0, -1.0]))
            body.relax_fingers(G, side, G[I["RightHand"]], D(12))
        elif style in ("together", "rotate"):
            # Arms forward at chest height, hands together; turned with the torso.
            Ry = ry(p["yaw"] + p["twist"])
            d = Ry @ unit(np.array([-sgn * 0.12, -0.05, 1.0]))
            R, Rf = body.arm_dir(G, side, d, palm=Ry @ np.array([-sgn, 0.0, 0.0]), elbow=D(10))
            body.relax_fingers(G, side, Rf, D(18))
        elif style == "chair":
            if side == "Left":
                body.swing_arm(G, side, p["sw"] * 0.3, D(20))
            else:
                S = x[I["RightArm"]]
                soma.arm_ik(N, G, x, side, RAIL, pole=np.array([-0.6, -0.4, -0.6]))
                body.fist(G, side, G[I["RightHand"]], D(40))
        elif style == "box":
            # Guard at the chin; a punch drives the fist straight ahead at shoulder height.
            punch = p["pl"] if side == "Left" else p["pr"]
            S = x[I[f"{side}Arm"]]
            Ry = ry(p["yaw"] + p["twist"])
            guard = S + Ry @ np.array([-sgn * 0.05, 0.03, 0.24])   # fists at the chin, a little apart
            hit = S + Ry @ np.array([-sgn * 0.12, 0.02, 0.97 * ARM])
            soma.arm_ik(N, G, x, side, (1 - punch) * guard + punch * hit, pole=Ry @ np.array([sgn * 0.6, -1.0, -0.2]))
            body.fist(G, side, G[I[f"{side}Hand"]], D(55))
        elif style == "floor" and p["hand"] > 0:
            # Hands planted on the floor ahead of the feet (burpee, squat thrust).
            S = x[I[f"{side}Arm"]]
            floor = np.array([sgn * 0.20, soma.WRIST_Y, HAND_Z])
            hang = S + np.array([0.0, -0.9 * ARM, 0.12])
            soma.arm_ik(N, G, x, side, (1 - p["hand"]) * hang + p["hand"] * floor, pole=np.array([sgn * 0.5, 0.2, -1.0]))
            soma.setr(G, f"{side}Hand", ry(-sgn * np.pi / 2))
        elif style == "touch2" and p["touch"] <= 0 and V == "lunge-touch-kick":
            body.swing_arm(G, side, p["sw"], p["el"])
        elif style == "touch2" and p["touch"] > 0:
            S = x[I[f"{side}Arm"]]
            if V == "lunge-touch-kick":
                fx = x[I["LeftFoot"]]
                floor = np.array([fx[0] + sgn * 0.10 - 0.08, 0.17, fx[2] + 0.15])
            elif V == "lateral-drop-and-touch":
                lead = "Left" if p["hx"] > 0 else "Right"
                fx = x[I[f"{lead}Foot"]]
                floor = fx + np.array([(0.10 if lead == "Right" else -0.10) + sgn * 0.08, 0.17 - fx[1], 0.18])
            else:
                floor = np.array([sgn * 0.12, 0.17, 0.25])         # fingertips to the floor
            hang = S + np.array([0.0, -0.92 * ARM, 0.08])
            soma.arm_ik(N, G, x, side, (1 - p["touch"]) * hang + p["touch"] * floor, pole=np.array([sgn * 0.5, 0.0, -1.0]))
            body.relax_fingers(G, side, G[I[f"{side}Hand"]], D(10))
        elif style == "rope":
            # Elbows in, forearms out to the sides, wrists turning the rope.
            body.swing_arm(G, side, D(15) + D(12) * np.sin(p["ph"]), D(55), abduct=D(22))
        elif style == "skate":
            # Both arms swing across the body toward the trailing leg's side.
            body.swing_arm(G, side, D(35) + p["asw"] * sgn * D(25), D(30), abduct=-p["asw"] * D(18))
        else:
            # Swinging arms (squats, jumps): forward by sw, overhead by up; asw swings them
            # opposite each other (marching).
            swing = p["sw"] + p["up"] * D(80) + sgn * p["asw"]
            if style == "touch":
                swing -= D(55) * p["touch"]          # the free arm goes back along the body
            body.swing_arm(G, side, swing, p["el"], abduct=p["ab"])


H, F = D(60), 0.0       # shorthand
ARMS = {
    "one-leg-squat": "swing", "one-leg-squat-touch": "touch", "one-leg-power-squat": "swing",
    "one-leg-squat-hops": "swing", "one-leg-deadlift": "swing", "side-lunge": "together",
    "reverse-lunge": "hips", "reverse-lunge-knee-lift": "hips", "lunge-rotation": "rotate",
    "lunge-touch-kick": "touch2", "plyo-split-squat": "swing", "power-squat": "swing",
    "chair-split-squat": "together", "chair-assist-squat": "swing", "chair-assist-split-squat": "chair",
    "march-in-place": "swing", "jump-rope-skip": "rope", "stand-and-box": "box", "1-2-box-and-kick": "box",
    "squat-and-box": "box", "skater": "skate", "side-to-side-hop": "skate", "side-to-side-shuffle": "swing",
    "drop-and-touch": "touch2", "lateral-drop-and-touch": "touch2", "burpees": "floor", "squat-thrusts": "floor",
    "long-jumps": "swing",
}
HAND_Z = 0.42
RAIL = None


def keys(v):
    stand = P()
    if v == "one-leg-squat":
        up = P(rz_=0.20, ry_=0.12, rp=D(30), sw=D(20), el=D(30))
        low = P(rz_=0.42, ry_=0.18, rp=D(35), hy=-0.30, hz=-0.10, tilt=D(32), sw=D(80), el=D(10))
        return [(up, 18), (up, 50), (low, 12), (low, 54), (up, 0)]
    if v == "one-leg-squat-touch":
        up = P(rz_=-0.30, ry_=0.10, rp=D(40), sw=D(5))
        low = P(rz_=-0.70, ry_=0.40, rp=D(50), hy=-0.40, hz=-0.18, tilt=D(85), touch=1.0)
        return [(up, 30), (up, 70), (low, 20), (low, 61), (up, 0)]
    if v == "one-leg-power-squat":
        low = P(rz_=-0.62, ry_=0.0, rp=D(55), hy=-0.30, hz=-0.08, tilt=D(35), sw=-D(35), el=D(40))
        air = P(rz_=0.22, ry_=0.35, rp=D(20), hy=0.10, tilt=D(5), sw=D(70), el=D(80), ly=0.10, lp=D(25))
        land = P(rz_=-0.20, ry_=0.10, rp=D(40), hy=-0.08, sw=D(20), el=D(40))
        return [(low, 18), (air, 14), (land, 29), (low, 0)]
    if v == "one-leg-squat-hops":
        low = P(rz_=-0.35, ry_=0.15, rp=D(45), hy=-0.16, tilt=D(28), sw=D(55), el=D(70))
        hop = P(rz_=-0.35, ry_=0.18, rp=D(45), hy=-0.04, ly=0.06, lp=D(25), tilt=D(22), sw=D(60), el=D(70))
        return [(low, 17), (hop, 17), (low, 0)]
    if v == "one-leg-deadlift":
        up = P(rz_=-0.08, ry_=0.03, rp=D(20), sw=D(0), el=D(10))
        low = P(rz_=-0.95, ry_=0.62, rp=D(10), hy=-0.05, hz=0.05, tilt=D(80), sw=D(5), el=D(10))
        return [(up, 30), (low, 54), (low, 30), (up, 54), (up, 0)]
    if v == "side-lunge":
        out = P(lx=0.55, hy=-0.28, hx=0.30, hz=-0.10, tilt=D(35))
        wide = P(lx=0.55, hy=-0.02, hx=0.10)
        return [(stand, 20), (wide, 25), (out, 25), (out, 25), (wide, 20), (stand, 0)]
    if v in ("reverse-lunge", "reverse-lunge-knee-lift", "lunge-rotation"):
        out = []
        for side in ("Left", "Right"):
            k = "rz_" if side == "Left" else "lz"   # the other foot steps
            kp = "rp" if side == "Left" else "lp"
            fwd = v == "lunge-rotation"
            step = 0.88 if fwd else -0.80
            low = P(**{k: step, kp: (0.0 if fwd else D(55))}, hy=-0.43, hz=(0.42 if fwd else -0.40) * abs(step),
                    twist=(D(35) * (1 if side == "Right" else -1) if fwd else 0.0))
            if fwd:
                # Forward lunge: the stepping foot is the front one, flat; the back foot rises.
                low = P(**{("lz" if side == "Left" else "rz_"): 0.88, ("rp" if side == "Left" else "lp"): D(55)},
                        hy=-0.43, hz=0.40, twist=D(35) * (1 if side == "Left" else -1))
            mid = dict(low)
            mid.update(hy=-0.02, twist=0.0)
            out += [(stand, 18), (mid, 32), (low, 30), (low, 30), (mid, 34)]
            if v == "reverse-lunge-knee-lift":
                lift = P(**{("ry_" if side == "Left" else "ly"): 0.48, ("rz_" if side == "Left" else "lz"): 0.30,
                            ("rp" if side == "Left" else "lp"): D(25)})
                out += [(lift, 24), (lift, 10)]
        out.append((stand, 0))
        return out
    if v == "lunge-touch-kick":
        kick = P(rz_=0.55, ry_=0.55, rp=D(0), sw=-D(20), el=D(50))
        low = P(rz_=-0.85, rp=D(55), hy=-0.46, hz=-0.22, tilt=D(62), touch=1.0)
        return [(stand, 10), (kick, 18), (low, 22), (low, 10), (stand, 0)]
    if v == "plyo-split-squat":
        a = P(lz=0.42, rz_=-0.42, rp=D(55), hy=-0.38, sw=D(30), el=D(70))
        b = P(rz_=0.42, lz=-0.42, lp=D(55), hy=-0.38, sw=D(30), el=D(70))
        air = P(hy=0.08, ly=0.12, ry_=0.12, lp=D(25), rp=D(25), sw=D(110), el=D(30), up=1.0)
        return [(a, 13), (air, 8), (b, 13), (air, 8), (a, 0)]
    if v == "power-squat":
        low = P(lx=0.05, rx_=-0.05, hy=-0.42, hz=-0.12, tilt=D(42), sw=-D(25), el=D(20))
        air = P(lx=0.05, rx_=-0.05, hy=0.10, ly=0.10, ry_=0.10, lp=D(30), rp=D(30), sw=D(100), el=D(15), up=1.0)
        st = P(lx=0.05, rx_=-0.05, sw=D(5))
        return [(st, 22), (low, 30), (air, 18), (st, 31), (st, 0)]
    if v == "chair-split-squat":
        top = P(rz_=-0.62, ry_=SEAT, rp=D(80), hz=-0.05)
        low = P(rz_=-0.62, ry_=SEAT, rp=D(80), hy=-0.30, hz=-0.12, tilt=D(15))
        return [(top, 12), (top, 30), (low, 12), (low, 30), (top, 0)]
    if v == "chair-assist-squat":
        low = P(hy=-0.43, hz=-0.20, tilt=D(45), sw=D(80), el=D(10), lx=0.05, rx_=-0.05)
        st = P(lx=0.05, rx_=-0.05, sw=D(10))
        return [(st, 20), (st, 42), (low, 20), (low, 44), (st, 0)]
    if v == "chair-assist-split-squat":
        top = P(lz=0.40, rz_=-0.42, rp=D(55), hz=0.0)
        low = P(lz=0.40, rz_=-0.42, rp=D(60), hy=-0.38, hz=-0.02)
        return [(top, 15), (top, 40), (low, 15), (low, 42), (top, 0)]
    if v == "march-in-place":
        a = P(ly=0.30, lz=0.18, lp=D(25), asw=-D(30), el=D(70))
        b = P(ry_=0.30, rz_=0.18, rp=D(25), asw=D(30), el=D(70))
        mid = P(el=D(60))
        return [(mid, 6), (a, 10), (mid, 10), (b, 10), (mid, 4), (mid, 0)][:-1] + [(mid, 0)]
    if v == "jump-rope-skip":
        dn = P(hy=-0.03, lx=-0.03, rx_=0.03, ph=0.0)
        air = P(hy=0.035, ly=0.035, ry_=0.035, lp=D(25), rp=D(25), lx=-0.03, rx_=0.03, ph=np.pi)
        dn2 = dict(dn); dn2["ph"] = 2 * np.pi
        air2 = dict(air); air2["ph"] = 3 * np.pi
        dn3 = dict(dn); dn3["ph"] = 4 * np.pi
        return [(dn, 12), (air, 12), (dn2, 12), (air2, 12), (dn3, 0)]
    if v in ("stand-and-box", "1-2-box-and-kick", "squat-and-box"):
        g = dict(lz=0.16, rz_=-0.16, rp=D(18), hy=-0.05, yaw=-D(20), twist=0.0)
        guard = P(**g)
        jab = P(**{**g, "pl": 1.0, "twist": -D(5)})
        cross = P(**{**g, "pr": 1.0, "twist": -D(25), "rp": D(30)})
        if v == "stand-and-box":
            return [(guard, 4), (jab, 7), (guard, 2), (cross, 8), (guard, 4), (guard, 0)]
        if v == "1-2-box-and-kick":
            kick = P(**{**g, "rz_": 0.50, "ry_": 0.55, "rp": D(5), "hy": -0.02, "tilt": -D(8)})
            return [(guard, 6), (jab, 7), (guard, 3), (cross, 8), (guard, 8), (kick, 10), (guard, 19), (guard, 0)]
        low = dict(g, hy=-0.40, hz=-0.12, tilt=D(35), lz=0.10, rz_=-0.10, lx=0.07, rx_=-0.07, rp=0.0, yaw=0.0)
        sq = P(**low)
        return [(P(**g), 10), (sq, 20), (P(**{**low, "pl": 1.0, "twist": -D(10)}), 8), (sq, 4),
                (P(**{**low, "pr": 1.0, "twist": D(10)}), 8),
                (sq, 26), (P(**g), 20), (P(**g), 0)]
    if v in ("skater", "side-to-side-hop"):
        w = 0.42 if v == "skater" else 0.24
        drop = -0.25 if v == "skater" else -0.12
        tilt = D(35) if v == "skater" else D(15)
        # Land on the left with the right leg crossing behind, then the mirror.
        L = P(hx=w, lx=w, rx_=w + 0.10, rz_=-0.35, ry_=0.10, rp=D(45), hy=drop, tilt=tilt, asw=1.0)
        R = P(hx=-w, rx_=-w, lx=-w - 0.10, lz=-0.35, ly=0.10, lp=D(45), hy=drop, tilt=tilt, asw=-1.0)
        air_lr = P(hy=0.06 if v == "skater" else 0.03, ly=0.08, ry_=0.08, lp=D(30), rp=D(30), tilt=D(15))
        n = 14 if v == "skater" else 9
        return [(L, n), (air_lr, n // 2 + 3), (R, n), (air_lr, n // 2 + 3), (L, 0)]
    if v == "side-to-side-shuffle":
        a = P(hx=0.18, lx=0.18, rx_=0.18, ry_=0.22, rz_=0.10, rp=D(25), asw=D(20), el=D(60))
        b = P(hx=-0.18, lx=-0.18, rx_=-0.18, ly=0.22, lz=0.10, lp=D(25), asw=-D(20), el=D(60))
        return [(a, 13), (b, 13), (a, 0)]
    if v == "drop-and-touch":
        st = P(lx=0.14, rx_=-0.14)
        low = P(lx=0.22, rx_=-0.22, hy=-0.52, hz=-0.18, tilt=D(58), touch=1.0)
        return [(st, 16), (low, 12), (low, 4), (st, 37), (st, 0)]
    if v == "lateral-drop-and-touch":
        st = P()
        Lo = P(lx=0.58, hx=0.38, hy=-0.48, hz=-0.14, tilt=D(66), touch=1.0)
        Ro = P(rx_=-0.58, hx=-0.38, hy=-0.48, hz=-0.14, tilt=D(66), touch=1.0)
        return [(st, 18), (Lo, 14), (Lo, 30), (st, 18), (Ro, 14), (Ro, 30), (st, 0)]
    if v in ("burpees", "squat-thrusts"):
        crouch = P(hy=-0.52, hz=-0.05, tilt=D(55), lz=0.02, rz_=0.02, lp=D(35), rp=D(35), hand=1.0)
        plank = P(hy=-0.50, hz=-0.25, tilt=D(76), lz=-1.25, rz_=-1.25, lp=D(70), rp=D(70), hand=1.0)
        if v == "squat-thrusts":
            return [(plank, 17), (crouch, 17), (plank, 0)]
        st = P(sw=D(5))
        jump = P(hy=0.12, ly=0.12, ry_=0.12, lp=D(30), rp=D(30), up=1.0, sw=D(100), el=D(10))
        return [(st, 14), (crouch, 12), (plank, 14), (plank, 8), (crouch, 14), (jump, 16), (st, 28), (st, 0)]
    if v == "long-jumps":
        st = P(sw=D(5))
        load = P(hy=-0.30, hz=-0.10, tilt=D(40), sw=-D(45), el=D(10))
        air = P(hz=0.40, hy=0.10, ly=0.18, ry_=0.18, lz=0.55, rz_=0.55, lp=D(35), rp=D(35), tilt=D(20), sw=D(80))
        land = P(hz=0.62, hy=-0.32, lz=0.80, rz_=0.80, tilt=D(40), sw=D(50), el=D(30))
        up = P(hz=0.80, lz=0.80, rz_=0.80)
        back1 = P(hz=0.40, lz=0.40, rz_=0.80, ly=0.0)
        return [(st, 14), (load, 16), (air, 12), (land, 14), (up, 22), (up, 12), (back1, 22), (st, 22), (st, 0)]
    raise SystemExit(f"unknown variant {v}")


if V == "chair-assist-split-squat":
    RAIL = np.array([-0.38, 0.92, 0.05])      # the chair back, beside the right hand
params = body.timeline(keys(V))
frames = [build(p) for p in params]
X = body.save(OUT, N, frames)
