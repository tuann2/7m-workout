"""Building blocks for exercise motions on top of soma.py.

An exercise script describes a few key poses as parameter dicts, how long each move
between them takes, and a `build(params)` function that turns one parameter dict into a
pose. `timeline()` eases the parameters between the keys frame by frame, so every clip is
a seamless loop when its last key equals its first.

SOMA space: Y up, +X the character's left, +Z forward (floor work: head toward +Z).
"""

import numpy as np

import soma

I = soma.I
rx, ry, rz = soma.rx, soma.ry, soma.rz
TOE_Y, WRIST_Y = soma.TOE_Y, soma.WRIST_Y
SIDES = (("Left", 1.0), ("Right", -1.0))


# ---------------------------------------------------------------- timing

def timeline(keys):
    """keys: [(params, frames_to_next), ...]; the last key's frames are ignored and the
    loop closes on it. Returns one params dict per frame, eased between keys."""
    out = []
    for (a, n), (b, _) in zip(keys[:-1], keys[1:]):
        for i in range(n):
            w = soma.ease(i / n) if n > 0 else 1.0
            out.append({k: a[k] + (b[k] - a[k]) * w if isinstance(a[k], (int, float)) else (a[k] if w < 0.5 else b[k])
                        for k in a})
    return out


def hold(params, frames):
    return (params, frames)


# ---------------------------------------------------------------- arms and hands

def arm_dir(G, side, d, palm, elbow=0.0, elbow_axis=None):
    """Point the upper arm along d with the palm facing `palm` (perpendicular part used);
    bend the elbow by `elbow` radians toward the palm side (the hinge with the palm forward
    in anatomical position is about the lateral axis). Fingers follow the hand."""
    sgn = 1.0 if side == "Left" else -1.0
    F0 = soma.frame_from_axes(np.array([sgn, 0, 0]), np.array([0.0, -1, 0]))
    F1 = soma.frame_from_axes(np.asarray(d, float), np.asarray(palm, float))
    R = F1 @ F0.T
    soma.setr(G, f"{side}Arm", R)
    # Flexion turns the forearm toward the palm: in the rest frame, rz(-sgn * angle).
    Rf = R @ rz(-sgn * elbow)
    soma.setr(G, f"{side}ForeArm", Rf)
    return R, Rf


def hand_frame(side, d, palm):
    """World rotation of a hand pointing along d with the palm facing `palm`."""
    sgn = 1.0 if side == "Left" else -1.0
    F0 = soma.frame_from_axes(np.array([sgn, 0, 0]), np.array([0.0, -1, 0]))
    return soma.frame_from_axes(np.asarray(d, float), np.asarray(palm, float)) @ F0.T


def hand_turn(G, side, R):
    soma.setr(G, f"{side}Hand", R)


def relax_fingers(G, side, base, curl=np.radians(14), thumb=0.5):
    """Curl the fingers a little from the hand's world rotation `base` (relaxed hand)."""
    sgn = 1.0 if side == "Left" else -1.0
    for finger in ("Index", "Middle", "Ring", "Pinky"):
        for j, c in ((2, 1.0), (3, 2.2), (4, 3.0)):
            soma.setr(G, f"{side}Hand{finger}{j}", base @ rz(-sgn * curl * c))
    soma.setr(G, f"{side}HandThumb2", base @ rz(-sgn * curl * thumb))


def fist(G, side, base, curl=np.radians(30)):
    relax_fingers(G, side, base, curl, thumb=1.0)


def hang(side):
    """Arm hanging at the side, palm toward the thigh."""
    sgn = 1.0 if side == "Left" else -1.0
    return rz(-sgn * np.pi / 2)


def swing_arm(G, side, swing, elbow, abduct=0.0, curl=np.radians(14)):
    """Hanging arm swung forward by `swing` (negative = back), elbow bent forward."""
    sgn = 1.0 if side == "Left" else -1.0
    base = rz(sgn * abduct) @ hang(side)
    R = rx(-swing) @ base
    Rf = rx(-swing - elbow) @ base
    soma.setr(G, f"{side}Arm", R)
    soma.setr(G, f"{side}ForeArm", Rf)
    relax_fingers(G, side, Rf, curl)
    return R, Rf


def hands_on_hips(G, x, side):
    """Hand resting on the hip, elbow out to the side."""
    sgn = 1.0 if side == "Left" else -1.0
    hip = x[I[f"{side}Leg"]]
    target = hip + np.array([sgn * 0.07, 0.10, 0.03])
    soma.arm_ik(soma_N(), G, x, side, target, pole=np.array([sgn * 1.0, 0.0, -0.4]))
    # Fingers forward and down on the hip bone, thumb behind.
    hand = ry(-sgn * np.radians(70)) @ rz(-sgn * np.radians(95))
    soma.setr(G, f"{side}Hand", hand)
    relax_fingers(G, side, hand, np.radians(10))


_N = None


def set_tpose(N):
    global _N
    _N = N


def soma_N():
    return _N


# ---------------------------------------------------------------- legs

def leg_angles(G, side, hip_flex, knee, abduct=0.0, ankle=0.0, yaw=0.0, base=None):
    """Thigh forward by hip_flex from hanging (negative = behind), knee bent by `knee`, foot
    pitched by `ankle` (+ = toes down), whole leg abducted/yawed; in the body frame `base`."""
    sgn = 1.0 if side == "Left" else -1.0
    B = np.eye(3) if base is None else base
    A = B @ ry(sgn * yaw) @ rz(sgn * abduct)
    soma.setr(G, f"{side}Leg", A @ rx(-hip_flex))
    soma.setr(G, f"{side}Shin", A @ rx(-hip_flex + knee))
    soma.setr(G, f"{side}Foot", A @ rx(-hip_flex + knee + ankle))


def foot_flat(G, side, yaw=0.0):
    """Foot flat on the floor, toes forward (turned by yaw about the vertical)."""
    soma.setr(G, f"{side}Foot", ry(yaw))


# ---------------------------------------------------------------- posture

def spine(G, flex=0.0, side=0.0, twist=0.0, base=None, head=None, split=(0.3, 0.35, 0.35)):
    """Spread flexion (+ forward), side bend (+ to the left) and twist (+ to the left)
    over Spine1, Spine2 and Chest, in the body frame `base`. The head gets `head` (world)
    or follows the chest."""
    B = np.eye(3) if base is None else base
    acc = np.zeros(3)
    for name, w in zip(("Spine1", "Spine2", "Chest"), split):
        acc = acc + w * np.array([flex, side, twist])
        soma.setr(G, name, B @ ry(acc[2]) @ rz(-acc[1]) @ rx(acc[0]))
    if head is not None:
        soma.setr(G, "Neck1", head)


def ground_hips(N, G, joints=("LeftToeBase", "RightToeBase"), height=TOE_Y, xz=None):
    """Hips position that puts the lowest of `joints` at `height` (x/z from `xz` or 0)."""
    x = soma.fk(N, G, np.zeros(3))
    low = min(x[I[j], 1] for j in joints)
    h = np.zeros(3) if xz is None else np.array([xz[0], 0.0, xz[1]])
    h[1] = height - low
    return h


def anchor_hips(N, G, joint, target):
    """Hips position that puts `joint` exactly at `target`."""
    x = soma.fk(N, G, np.zeros(3))
    return np.asarray(target, float) - x[I[joint]]


# Lying on the back, head toward +Z, face up: body X -> -X, Y -> +Z, Z -> +Y.
SUPINE = np.array([[-1.0, 0, 0], [0, 0, 1], [0, 1, 0]])
# Face down, head toward +Z (push-up family): body Y -> +Z, Z -> -Y.
PRONE = rx(np.pi / 2)


def save(path, N, frames, contacts=None):
    """frames: list of (G, hips); contacts: {group: [bool]}; prints the soma checks."""
    X = soma.save(path, N, frames, contacts=contacts)
    soma.report(X)
    print("wrote", path)
    return X
