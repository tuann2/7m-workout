"""MediaPipe world landmarks -> SOMA-77 motion (.npz) for kimodo_retarget.py.

    <lab .venv python> mp_to_soma.py pose.npz soma_tpose.npy OUT.npz [--start S --end E] [--no-yaw]

Per frame: smooth landmarks (Savitzky-Golay), turn to SOMA axes (Y up, +X character left,
+Z forward), remove the clip's mean facing so the character faces the camera, then build
world rotations relative to the T-pose:
  hips/chest/head from frames (left-right + up), spine and neck blended between them;
  limbs as the smallest swing from the parent's rotation onto the observed bone direction.
Hips travel comes from the hips relative to the feet (feet assumed planted), scaled to
SOMA leg length. Frame 0 is a standing T-pose for the retargeter's hip scale. Output 30 fps.
"""

import argparse
import os
import sys

import numpy as np
from scipy.signal import savgol_filter
from scipy.spatial.transform import Rotation, Slerp

LAB = os.path.expanduser(os.environ.get("ASSETFURNACE_DIR", "~/tools/image-to-3dlab"))
sys.path.insert(0, os.path.join(LAB, "scripts"))
import kimodo_retarget as kr  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("pose")
ap.add_argument("tpose")
ap.add_argument("out")
ap.add_argument("--start", type=float, default=0.0, help="seconds")
ap.add_argument("--end", type=float, default=None, help="seconds")
ap.add_argument("--no-yaw", action="store_true", help="keep the facing from the video")
ap.add_argument("--flat-feet", action="store_true", help="feet flat on the floor, keep only their heading")
ap.add_argument("--head-blend", type=float, default=1.0, help="0 = head follows the chest, 1 = as tracked")
ap.add_argument("--anchor", choices=["feet", "hands"], default="feet",
                help="what stays planted: feet (standing work) or hands (floor work)")
ap.add_argument("--level", action="store_true", help="level the floor from the contact points (tilted camera)")
ap.add_argument("--loop-blend", type=int, default=0, help="frames at the end eased back onto the first frame")
args = ap.parse_args()

d = np.load(args.pose)
src_fps = float(d["fps"])
W = d["world"].copy()
a = int(args.start * src_fps)
b = int(args.end * src_fps) if args.end else len(W)
W = W[a:b]
assert not np.isnan(W).any(), "frames without a person in the range"

# MediaPipe (x image-right = person's left when facing camera, y down, z away) -> SOMA.
W = W * np.array([1.0, -1.0, -1.0])
W = savgol_filter(W, window_length=9, polyorder=2, axis=0)

L = dict(nose=0, lear=7, rear=8, lsh=11, rsh=12, lel=13, rel=14, lwr=15, rwr=16, lpi=17, rpi=18,
         lin=19, rin=20, lhip=23, rhip=24, lkn=25, rkn=26, lan=27, ran=28, lhe=29, rhe=30,
         lft=31, rft=32)


def P(name):
    return W[:, L[name]]


# Remove the mean facing (yaw) so the character faces +Z.
if not args.no_yaw:
    lr = P("lhip") - P("rhip") + P("lsh") - P("rsh")
    yaw = np.arctan2(-lr[:, 2], lr[:, 0]).mean()   # angle of the left-right axis from +X
    R = Rotation.from_euler("y", -yaw).as_matrix()
    W = W @ R.T
    print(f"removed mean yaw {np.degrees(yaw):.1f} deg")

CONTACTS = ["lhe", "rhe", "lft", "rft"] + (["lwr", "rwr", "lin", "rin", "lpi", "rpi"] if args.anchor == "hands" else [])

# Level the floor: fit a plane through the lower contact points and turn its normal to +Y.
if args.level:
    pts = np.concatenate([P(n) for n in CONTACTS])
    for _ in range(3):
        c = pts.mean(0)
        normal = np.linalg.svd(pts - c)[2][-1]
        normal *= np.sign(normal[1])
        h = (pts - c) @ normal
        pts = pts[h <= np.percentile(h, 60)]
    R = kr.rotation_between(normal, np.array([0.0, 1.0, 0.0]))
    W = W @ R.T
    print(f"levelled the floor by {np.degrees(np.arccos(np.clip(normal[1], -1, 1))):.1f} deg")

I = kr.SOMA_INDEX
PAR = kr.SOMA77_PARENTS
N = np.load(args.tpose)
T = len(W)


def unit(v):
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


def frame(lr, up):
    """Rotation whose columns are (left, up, forward) built from a left-right and an up vector."""
    x = unit(lr)
    y = unit(up - (up * x).sum(-1, keepdims=True) * x)
    z = np.cross(x, y)
    return np.stack([x, y, z], axis=-1)


def swing(parent_rot, rest_dir, target_dir):
    """parent rotation, then the smallest turn taking the parent-carried rest dir onto target."""
    out = np.empty((T, 3, 3))
    for t in range(T):
        cur = parent_rot[t] @ rest_dir
        out[t] = kr.rotation_between(cur, target_dir[t]) @ parent_rot[t]
    return out


def rest(a, b):
    return unit(N[I[b]] - N[I[a]])


def slerp_rot(r0, r1, w):
    out = np.empty_like(r0)
    for t in range(T):
        s = Slerp([0, 1], Rotation.from_matrix([r0[t], r1[t]]))
        out[t] = s([w]).as_matrix()[0]
    return out


hip_mid = (P("lhip") + P("rhip")) / 2
sh_mid = (P("lsh") + P("rsh")) / 2
ear_mid = (P("lear") + P("rear")) / 2

# Rest frames of the same constructions on the SOMA T-pose.
F_hips0 = frame(N[I["LeftLeg"]] - N[I["RightLeg"]], N[I["Chest"]] - N[I["Hips"]])
F_chest0 = frame(N[I["LeftArm"]] - N[I["RightArm"]], N[I["Neck1"]] - N[I["Hips"]])
F_head0 = frame(N[I["LeftEye"]] - N[I["RightEye"]], N[I["HeadEnd"]] - N[I["Neck1"]])

G_hips = frame(P("lhip") - P("rhip"), sh_mid - hip_mid) @ F_hips0.T
G_chest = frame(P("lsh") - P("rsh"), sh_mid - hip_mid) @ F_chest0.T
G_head = frame(P("lear") - P("rear"), ear_mid - sh_mid) @ F_head0.T

G = np.repeat(np.eye(3)[None, None], T, axis=0).repeat(77, axis=1)


def assign(root, rot):
    stack = [I[root]]
    while stack:
        j = stack.pop()
        G[:, j] = rot
        stack += [k for k, p in enumerate(PAR) if p == j]


assign("Hips", G_hips)
assign("Spine1", slerp_rot(G_hips, G_chest, 1 / 3))
assign("Spine2", slerp_rot(G_hips, G_chest, 2 / 3))
assign("Chest", G_chest)
G_head = slerp_rot(G_chest, G_head, args.head_blend)
assign("Neck1", slerp_rot(G_chest, G_head, 0.5))
assign("Head", G_head)

for side, s in (("Left", "l"), ("Right", "r")):
    up_arm = swing(G_chest, rest(f"{side}Arm", f"{side}ForeArm"), unit(P(f"{s}el") - P(f"{s}sh")))
    assign(f"{side}Arm", up_arm)
    fore = swing(up_arm, rest(f"{side}ForeArm", f"{side}Hand"), unit(P(f"{s}wr") - P(f"{s}el")))
    assign(f"{side}ForeArm", fore)
    # Hand: full frame from the finger direction and the index-to-pinky line (palm plane).
    hand_tip = (P(f"{s}in") + P(f"{s}pi")) / 2
    sign = 1.0 if side == "Left" else -1.0
    fingers, across = hand_tip - P(f"{s}wr"), P(f"{s}in") - P(f"{s}pi")
    if args.anchor == "hands":
        # Planted hands: palm flat on the floor, keep only the fingers' heading. In the rest
        # frame cross(fingers, index-to-pinky) is -Y for the left hand and +Y for the right.
        fingers = fingers * np.array([1.0, 0, 1])
        across = np.cross(np.array([0.0, -sign, 0.0]), fingers)
    F_obs = frame(fingers, across)
    F_rest = frame(np.array([sign, 0.0, 0.0]), np.array([0.0, 0.0, 1.0]))
    assign(f"{side}Hand", F_obs @ F_rest.T)
    thigh = swing(G_hips, rest(f"{side}Leg", f"{side}Shin"), unit(P(f"{s}kn") - P(f"{s}hip")))
    assign(f"{side}Leg", thigh)
    shin = swing(thigh, rest(f"{side}Shin", f"{side}Foot"), unit(P(f"{s}an") - P(f"{s}kn")))
    assign(f"{side}Shin", shin)
    foot_dir = unit(P(f"{s}ft") - P(f"{s}an"))
    if args.flat_feet:
        r0 = N[I[f"{side}ToeBase"]] - N[I[f"{side}Foot"]]
        heading = unit(foot_dir * np.array([1.0, 0, 1]))
        foot_dir = unit(heading * np.hypot(r0[0], r0[2]) + np.array([0, r0[1], 0]))
    assign(f"{side}Foot", swing(shin, rest(f"{side}Foot", f"{side}ToeBase"), foot_dir))

# Hips track: hips relative to what stays planted, scaled to SOMA proportions.
feet = np.mean([P(n) for n in CONTACTS], axis=0)
floor_y = np.minimum.reduce([P(n)[:, 1] for n in CONTACTS])
person_leg = np.linalg.norm(P("lhip") - P("lkn"), axis=1).mean() + np.linalg.norm(P("lkn") - P("lan"), axis=1).mean()
soma_leg = np.linalg.norm(N[I["LeftLeg"]] - N[I["LeftShin"]]) + np.linalg.norm(N[I["LeftShin"]] - N[I["LeftFoot"]])
scale = soma_leg / person_leg
hips = np.stack([(hip_mid[:, 0] - feet[:, 0]), hip_mid[:, 1] - floor_y, hip_mid[:, 2] - feet[:, 2]], axis=1) * scale


def fk(Gt, h):
    x = np.zeros((77, 3))
    x[0] = h
    for j, p in enumerate(PAR):
        if p >= 0:
            x[j] = x[p] + Gt[p] @ (N[j] - N[p])
    return x


# Put the contacts on the floor: shift the hips track so the lowest contact joint sits at
# its resting height (ball of foot 0.03, wrist 0.045).
TOE_Y = 0.03
REST_Y = {"LeftToeBase": TOE_Y, "RightToeBase": TOE_Y, "LeftFoot": 0.08, "RightFoot": 0.08}
if args.anchor == "hands":
    REST_Y.update({"LeftHand": 0.045, "RightHand": 0.045})
for t in range(T):
    x = fk(G[t], hips[t])
    hips[t, 1] -= min(x[I[n], 1] - y for n, y in REST_Y.items())

# Loop: ease the last frames back onto the first so the clip repeats without a jump.
if args.loop_blend:
    n = args.loop_blend
    for i in range(n):
        w = 0.5 - 0.5 * np.cos(np.pi * (i + 1) / n)
        t = T - n + i
        for j in range(77):
            G[t, j] = Slerp([0, 1], Rotation.from_matrix([G[t, j], G[0, j]]))([w]).as_matrix()[0]
        hips[t] = hips[t] * (1 - w) + hips[0] * w

# Resample to 30 fps.
t_src = np.arange(T) / src_fps
t_dst = np.arange(0, t_src[-1], 1 / 30)
G30 = np.empty((len(t_dst), 77, 3, 3))
for j in range(77):
    G30[:, j] = Slerp(t_src, Rotation.from_matrix(G[:, j]))(t_dst).as_matrix()
hips30 = np.stack([np.interp(t_dst, t_src, hips[:, k]) for k in range(3)], axis=1)

standing = np.repeat(np.eye(3)[None], 77, axis=0)
st_hips = np.array([0.0, TOE_Y - N[I["LeftToeBase"], 1], 0.0])
Gs = np.concatenate([standing[None], G30])
hips_all = np.concatenate([st_hips[None], hips30])
joints0 = fk(standing, st_hips)
xs = np.array([fk(Gs[t], hips_all[t]) for t in range(len(Gs))])
knee = [np.degrees(np.arccos(np.clip(unit(x[I["LeftShin"]] - x[I["LeftLeg"]]) @ unit(x[I["LeftFoot"]] - x[I["LeftShin"]]), -1, 1))) for x in xs[1:]]
print(f"frames {len(Gs)} at 30 fps ({len(G30)/30:.2f} s), scale {scale:.3f}, "
      f"hips y {hips30[:,1].min():.3f}-{hips30[:,1].max():.3f}, knee flexion {min(knee):.0f}-{max(knee):.0f} deg, "
      f"lowest joint {xs[1:, :, 1].min():.3f}")
np.savez(args.out, quats=kr.matrices_to_quaternions(Gs).astype(np.float32),
         joints0=joints0.astype(np.float32), hips=hips_all.astype(np.float32), fps=np.float32(30))
print("wrote", args.out)
