"""Form metrics for one exercise, from either a MediaPipe pose file or a SOMA-77 motion.

Only summary numbers come out (tempo, joint-angle extremes, ratios), the functional facts
of the technique; no trajectory is written anywhere.

    python form_metrics.py pushup|climber|squat mp  POSE.npz
    python form_metrics.py pushup|climber|squat soma MOTION.npz SOMA_TPOSE.npy
"""
import os
import sys

import numpy as np

LAB = os.path.expanduser(os.environ.get("ASSETFURNACE_DIR", "~/tools/image-to-3dlab"))
sys.path.insert(0, os.path.join(LAB, "scripts"))

kind, src, path = sys.argv[1], sys.argv[2], sys.argv[3]
NAMES = ["lsh", "rsh", "lel", "rel", "lwr", "rwr", "lhip", "rhip", "lkn", "rkn", "lan", "ran", "lft", "rft", "nose"]

if src == "mp":
    d = np.load(path)
    W = d["world"] * np.array([1.0, -1.0, -1.0])  # Y up
    fps = float(d["fps"])
    idx = dict(lsh=11, rsh=12, lel=13, rel=14, lwr=15, rwr=16, lhip=23, rhip=24, lkn=25, rkn=26,
               lan=27, ran=28, lft=31, rft=32, nose=0)
    J = {k: W[:, v] for k, v in idx.items()}
else:
    import kimodo_retarget as kr
    g, j0, hips = kr.load_motion(__import__("pathlib").Path(path))
    g, hips = g[1:], hips[1:]  # drop the standing T-pose frame
    N = np.load(sys.argv[4])
    fps = 30.0
    X = np.zeros((len(g), 77, 3))
    for t in range(len(g)):
        X[t, 0] = hips[t]
        for j, p in enumerate(kr.SOMA77_PARENTS):
            if p >= 0:
                X[t, j] = X[t, p] + g[t, p] @ (N[j] - N[p])
    I = kr.SOMA_INDEX
    m = dict(lsh="LeftArm", rsh="RightArm", lel="LeftForeArm", rel="RightForeArm", lwr="LeftHand",
             rwr="RightHand", lhip="LeftLeg", rhip="RightLeg", lkn="LeftShin", rkn="RightShin",
             lan="LeftFoot", ran="RightFoot", lft="LeftToeBase", rft="RightToeBase", nose="Head")
    J = {k: X[:, I[v]] for k, v in m.items()}

T = len(J["lsh"])


def ang(a, b, c):
    """Interior angle at b, degrees, per frame."""
    u, v = a - b, c - b
    cos = (u * v).sum(1) / np.linalg.norm(u, axis=1) / np.linalg.norm(v, axis=1)
    return np.degrees(np.arccos(np.clip(cos, -1, 1)))


def mid(a, b):
    return (J[a] + J[b]) / 2


def incl(v):
    """Angle of a vector above the horizontal, degrees."""
    return np.degrees(np.arctan2(v[:, 1], np.linalg.norm(v[:, [0, 2]], axis=1)))


def pr(name, x, fmt="{:.0f}"):
    print(f"  {name:38s} " + fmt.format(x))


sh, hp, an = mid("lsh", "rsh"), mid("lhip", "rhip"), mid("lan", "ran")
print(f"{kind} [{src}] {T} frames at {fps:.0f} fps = {T / fps:.2f} s")
if kind == "pushup":
    elbow = (ang(J["lsh"], J["lel"], J["lwr"]) + ang(J["rsh"], J["rel"], J["rwr"])) / 2
    arm_len = (np.linalg.norm(J["lsh"] - J["lel"], axis=1) + np.linalg.norm(J["lel"] - J["lwr"], axis=1)).mean()
    sh_h = (sh[:, 1] - mid("lwr", "rwr")[:, 1]) / arm_len
    bottom, top = sh_h.argmin(), sh_h.argmax()
    pr("elbow angle top / bottom (deg)", f"{elbow[top]:.0f} / {elbow[bottom]:.0f}", "{}")
    pr("shoulder height over wrist, bottom (x arm)", sh_h[bottom], "{:.2f}")
    pr("body line (shoulder->ankle) top / bottom", f"{-incl(an - sh)[top]:.0f} / {-incl(an - sh)[bottom]:.0f} deg", "{}")
    hip_sag = ang(J["lsh"], J["lhip"], J["lan"])
    pr("hip angle (180 = straight) min", hip_sag.min())
    hw = np.linalg.norm(J["lwr"] - J["rwr"], axis=1).mean() / np.linalg.norm(J["lsh"] - J["rsh"], axis=1).mean()
    pr("hand width / shoulder width", hw, "{:.2f}")
    flare = (ang(J["lhip"], J["lsh"], J["lel"]) + ang(J["rhip"], J["rsh"], J["rel"])) / 2
    pr("upper arm to torso angle at bottom", flare[bottom])
    wrist_vs_sh = (mid("lwr", "rwr") - sh)
    body_dir = (sh - hp) / np.linalg.norm(sh - hp, axis=1, keepdims=True)
    pr("wrists ahead(+)/behind(-) shoulders, bottom (x arm)", (wrist_vs_sh[bottom] @ body_dir[bottom]) / arm_len, "{:+.2f}")
    s = sh_h - sh_h.min()
    down = s < 0.5 * s.max()
    pr("share of the loop in the lower half", down.mean(), "{:.2f}")
elif kind == "climber":
    for side in ("l", "r"):
        hipf = ang(sh, J[f"{side}hip"], J[f"{side}kn"])
        knee = ang(J[f"{side}hip"], J[f"{side}kn"], J[f"{side}an"])
        pr(f"{side}: hip angle min (torso-thigh, deg)", hipf.min())
        pr(f"{side}: knee angle at that frame", knee[hipf.argmin()])
    leg_len = (np.linalg.norm(J["lhip"] - J["lkn"], axis=1) + np.linalg.norm(J["lkn"] - J["lan"], axis=1)).mean()
    feet_y = np.stack([J["lft"][:, 1], J["rft"][:, 1]], 1)
    floor = np.percentile(feet_y.min(1), 10)
    lift = (feet_y.max(1) - floor) / leg_len
    pr("higher foot above floor, max (x leg)", lift.max(), "{:.2f}")
    pr("frames with both feet near floor (<0.08 leg)", (lift < 0.08).mean(), "{:.2f}")
    pr("hips above shoulders (x leg), mean", ((hp[:, 1] - sh[:, 1]) / leg_len).mean(), "{:+.2f}")
    fwd = np.stack([ang(sh, J["lhip"], J["lkn"]), ang(sh, J["rhip"], J["rkn"])], 1).argmin(1)
    switches = (np.diff(fwd) != 0).sum()
    pr("leg switches in clip", switches)
    pr("seconds per drive (approx)", T / fps / max(switches, 1), "{:.2f}")
elif kind == "plank":
    elbow = (ang(J["lsh"], J["lel"], J["lwr"]) + ang(J["rsh"], J["rel"], J["rwr"])) / 2
    pr("elbow angle (mean)", elbow.mean())
    up = (J["lsh"] - J["lel"] + J["rsh"] - J["rel"]) / 2
    pr("upper arm from vertical (mean)", (90 - incl(up)).mean())
    pr("hip angle shoulder-hip-ankle (mean, 180 = straight)", ang(sh, hp, an).mean())
    pr("body line shoulder->ankle below horizontal (mean)", -incl(an - sh).mean())
    leg_len = np.linalg.norm(J["lhip"] - J["lan"], axis=1).mean()
    pr("hip height wobble, std (x leg)", hp[:, 1].std() / leg_len, "{:.3f}")
elif kind == "side-plank":
    pr("hip angle shoulder-hip-ankle (mean)", ang(sh, hp, an).mean())
    pr("body line shoulder->ankle below horizontal (mean)", -incl(an - sh).mean())
    low_side = "l" if J["lsh"][:, 1].mean() < J["rsh"][:, 1].mean() else "r"
    top = "r" if low_side == "l" else "l"
    pr(f"support side ({low_side}) elbow angle (mean)", ang(J[f"{low_side}sh"], J[f"{low_side}el"], J[f"{low_side}wr"]).mean())
    sup = J[f"{low_side}sh"] - J[f"{low_side}el"]
    pr("support upper arm from vertical (mean)", (90 - incl(sup)).mean())
    pr(f"top arm ({top}) hip-shoulder-wrist (mean)", ang(J[f"{top}hip"], J[f"{top}sh"], J[f"{top}wr"]).mean())
    pr("feet apart / hip width (mean)", (np.linalg.norm(J["lan"] - J["ran"], axis=1)
       / np.linalg.norm(J["lhip"] - J["rhip"], axis=1)).mean(), "{:.2f}")
    leg_len = np.linalg.norm(J["lhip"] - J["lan"], axis=1).mean()
    pr("hip height wobble, std (x leg)", hp[:, 1].std() / leg_len, "{:.3f}")
elif kind == "jacks":
    arm = (ang(J["lhip"], J["lsh"], J["lwr"]) + ang(J["rhip"], J["rsh"], J["rwr"])) / 2
    elbow = (ang(J["lsh"], J["lel"], J["lwr"]) + ang(J["rsh"], J["rel"], J["rwr"])) / 2
    width = np.linalg.norm(J["lan"] - J["ran"], axis=1) / np.linalg.norm(J["lhip"] - J["rhip"], axis=1)
    top = arm.argmax()
    pr("arm raise hip-shoulder-wrist min / max", f"{arm.min():.0f} / {arm.max():.0f}", "{}")
    pr("elbow angle at arms-up", elbow[top])
    pr("elbow angle at arms-down", elbow[arm.argmin()])
    pr("ankle width / hip width min / max", f"{width.min():.2f} / {width.max():.2f}", "{}")
    leg_len = np.linalg.norm(J["lhip"] - J["lan"], axis=1).mean()
    pr("hip rise range (x leg)", (hp[:, 1].max() - hp[:, 1].min()) / leg_len, "{:.3f}")
    reps = ((arm[1:] > arm.mean()) & (arm[:-1] <= arm.mean())).sum()
    pr("arm cycles in clip", reps)
    wide = width > (width.min() + width.max()) / 2
    pr("share of time feet wide", wide.mean(), "{:.2f}")
elif kind == "squat":
    knee = (ang(J["lhip"], J["lkn"], J["lan"]) + ang(J["rhip"], J["rkn"], J["ran"])) / 2
    b = knee.argmin()
    thigh = np.linalg.norm(J["lhip"] - J["lkn"], axis=1).mean()
    pr("knee angle standing / bottom", f"{knee.max():.0f} / {knee[b]:.0f}", "{}")
    pr("hip below(-)/above(+) knee at bottom (x thigh)", (hp[b, 1] - mid("lkn", "rkn")[b, 1]) / thigh, "{:+.2f}")
    pr("torso lean from vertical at bottom", 90 - incl(sh - hp)[b])
    arm = (ang(J["lhip"], J["lsh"], J["lwr"]) + ang(J["rhip"], J["rsh"], J["rwr"])) / 2
    pr("arm raise (hip-shoulder-wrist) at bottom", arm[b])
    pr("arm raise standing (first frame)", arm[0])
    pr("stance: ankle width / hip width", np.linalg.norm(J["lan"] - J["ran"], axis=1).mean()
       / np.linalg.norm(J["lhip"] - J["rhip"], axis=1).mean(), "{:.2f}")
    dip = knee < knee.max() - 0.5 * (knee.max() - knee.min())
    pr("seconds in the lower half", dip.sum() / fps, "{:.2f}")
    still = np.abs(np.gradient(knee)) * fps < 20
    pr("seconds nearly still", still.sum() / fps, "{:.2f}")
elif kind == "highknees":
    leg_len = (np.linalg.norm(J["lhip"] - J["lkn"], axis=1) + np.linalg.norm(J["lkn"] - J["lan"], axis=1)).mean()
    for side in ("l", "r"):
        hipf = ang(sh, J[f"{side}hip"], J[f"{side}kn"])
        pr(f"{side}: hip angle min (torso-thigh, deg)", hipf.min())
        pr(f"{side}: knee angle at that frame", ang(J[f"{side}hip"], J[f"{side}kn"], J[f"{side}an"])[hipf.argmin()])
    th = np.maximum(incl(J["lkn"] - J["lhip"]), incl(J["rkn"] - J["rhip"]))
    pr("higher thigh above horizontal, max (deg)", th.max())
    up = np.stack([J["lkn"][:, 1], J["rkn"][:, 1]], 1).argmax(1)
    drives = (np.diff(up) != 0).sum()
    pr("knee drives in clip", drives)
    pr("seconds per drive (approx)", T / fps / max(drives, 1), "{:.2f}")
    elbow = (ang(J["lsh"], J["lel"], J["lwr"]) + ang(J["rsh"], J["rel"], J["rwr"])) / 2
    pr("elbow angle (mean)", elbow.mean())
    pr("torso lean from vertical (mean, + forward)", (90 - incl(sh - hp)).mean())
elif kind == "crunch":
    lift = incl(sh - hp)
    pr("torso above floor min / max (deg)", f"{lift.min():.0f} / {lift.max():.0f}", "{}")
    knee = (ang(J["lhip"], J["lkn"], J["lan"]) + ang(J["rhip"], J["rkn"], J["ran"])) / 2
    pr("knee angle (mean)", knee.mean())
    pr("thigh above floor (mean, deg)", ((incl(J["lkn"] - J["lhip"]) + incl(J["rkn"] - J["rhip"])) / 2).mean())
    arm = (incl(J["lwr"] - J["lsh"]) + incl(J["rwr"] - J["rsh"])) / 2
    pr("arms above horizontal at top / bottom (deg)", f"{arm[lift.argmax()]:.0f} / {arm[lift.argmin()]:.0f}", "{}")
    m = (lift.max() + lift.min()) / 2
    reps = ((lift[1:] > m) & (lift[:-1] <= m)).sum()
    pr("reps in clip", reps)
    pr("seconds per rep", T / fps / max(reps, 1), "{:.2f}")
    pr("share of time in the upper half", (lift > m).mean(), "{:.2f}")
elif kind == "lunge":
    lk, rk = ang(J["lhip"], J["lkn"], J["lan"]), ang(J["rhip"], J["rkn"], J["ran"])
    knee = np.minimum(lk, rk)
    b = knee.argmin()
    front = "l" if J["lan"][b, 2] - J["ran"][b, 2] > 0 else "r"
    pr("front knee / back knee at bottom (deg)", f"{min(lk[b], rk[b]):.0f} / {max(lk[b], rk[b]):.0f}", "{}")
    leg_len = (np.linalg.norm(J["lhip"] - J["lkn"], axis=1) + np.linalg.norm(J["lkn"] - J["lan"], axis=1)).mean()
    pr("step length at bottom (x leg)", np.linalg.norm((J["lan"] - J["ran"])[b][[0, 2]]) / leg_len, "{:.2f}")
    pr("torso lean from vertical at bottom", 90 - incl(sh - hp)[b])
    thr = knee.max() - 0.5 * (knee.max() - knee.min())
    low = knee < thr
    reps = ((low[1:]) & (~low[:-1])).sum()
    pr("reps in clip", reps)
    pr("seconds per rep", T / fps / max(reps, 1), "{:.2f}")
    pr("share of time in the lower half", low.mean(), "{:.2f}")
    pr("stand: knee angle (max)", knee.max())
elif kind == "wallsit":
    knee = (ang(J["lhip"], J["lkn"], J["lan"]) + ang(J["rhip"], J["rkn"], J["ran"])) / 2
    pr("knee angle (mean)", knee.mean())
    pr("hip angle shoulder-hip-knee (mean)", ((ang(sh, J["lhip"], J["lkn"]) + ang(sh, J["rhip"], J["rkn"])) / 2).mean())
    pr("torso from vertical (mean)", (90 - incl(sh - hp)).mean())
    pr("shin from vertical (mean)", (90 - incl(mid("lkn", "rkn") - an)).mean())
    pr("thigh above horizontal (mean)", incl(mid("lkn", "rkn") - hp).mean())
    pr("feet apart / hip width", (np.linalg.norm(J["lan"] - J["ran"], axis=1)
       / np.linalg.norm(J["lhip"] - J["rhip"], axis=1)).mean(), "{:.2f}")
elif kind == "stepup":
    leg_len = (np.linalg.norm(J["lhip"] - J["lkn"], axis=1) + np.linalg.norm(J["lkn"] - J["lan"], axis=1)).mean()
    dy = (J["lan"][:, 1] - J["ran"][:, 1]) / leg_len
    pr("feet height difference max / min (x leg)", f"{dy.max():+.2f} / {dy.min():+.2f}", "{}")
    step = np.abs(dy) > 0.25
    for side in ("l", "r"):
        k = ang(J[f"{side}hip"], J[f"{side}kn"], J[f"{side}an"])
        pr(f"{side}: knee angle min", k.min())
    pr("torso lean from vertical, max (+ forward)", (90 - incl(sh - hp)).max())
    pr("share of time one foot up (|dy| > 0.25 leg)", step.mean(), "{:.2f}")
    sw = ((step[1:]) & (~step[:-1])).sum()
    pr("step-ups in clip", sw)
    pr("seconds per step-up", T / fps / max(sw, 1), "{:.2f}")
elif kind == "dip":
    elbow = (ang(J["lsh"], J["lel"], J["lwr"]) + ang(J["rsh"], J["rel"], J["rwr"])) / 2
    pr("elbow angle top / bottom", f"{elbow.max():.0f} / {elbow.min():.0f}", "{}")
    knee = (ang(J["lhip"], J["lkn"], J["lan"]) + ang(J["rhip"], J["rkn"], J["ran"])) / 2
    pr("knee angle (mean)", knee.mean())
    pr("torso from vertical (mean)", (90 - incl(sh - hp)).mean())
    pr("hip angle shoulder-hip-knee (mean)", ((ang(sh, J["lhip"], J["lkn"]) + ang(sh, J["rhip"], J["rkn"])) / 2).mean())
    m = (elbow.max() + elbow.min()) / 2
    reps = ((elbow[1:] < m) & (elbow[:-1] >= m)).sum()
    pr("reps in clip", reps)
    pr("seconds per rep", T / fps / max(reps, 1), "{:.2f}")
    pr("share of time in the lower half", (elbow < m).mean(), "{:.2f}")
elif kind == "pushrot":
    elbow = (ang(J["lsh"], J["lel"], J["lwr"]) + ang(J["rsh"], J["rel"], J["rwr"])) / 2
    pr("elbow angle max / min", f"{elbow.max():.0f} / {elbow.min():.0f}", "{}")
    tilt = np.abs(incl(J["lsh"] - J["rsh"]))
    pr("shoulder line tilt max (deg, 90 = stacked)", tilt.max())
    free = np.maximum(incl(J["lwr"] - J["lsh"]), incl(J["rwr"] - J["rsh"]))
    pr("raised arm above horizontal, max (deg)", free.max())
    pr("hip angle shoulder-hip-ankle (min)", ang(sh, hp, an).min())
    rot = tilt > 45
    pr("rotations in clip", ((rot[1:]) & (~rot[:-1])).sum())
    pr("share of time rotated (> 45 deg)", rot.mean(), "{:.2f}")
    low = elbow < (elbow.max() + elbow.min()) / 2
    pr("push-ups in clip", ((low[1:]) & (~low[:-1])).sum())
elif kind == "generic":
    # Any exercise: tempo from the strongest repeat in the motion, then joint-angle ranges.
    rel = np.concatenate([J[k] - hp for k in NAMES if k not in ("lhip", "rhip")], axis=1)
    rel = rel - rel.mean(0)
    sig = rel @ np.linalg.svd(rel, full_matrices=False)[2][0]
    ac = np.correlate(sig, sig, "full")[T - 1:]
    ac = ac / ac[0]
    lag = next((i for i in range(int(0.4 * fps), T - 2) if ac[i] >= ac[i - 1] and ac[i] >= ac[i + 1] and ac[i] > 0.3), T)
    pr("seconds per cycle (strongest repeat)", lag / fps, "{:.2f}")

    def rng(name, a):
        pr(name + " min / max", f"{a.min():.0f} / {a.max():.0f}", "{}")
    rng("l elbow", ang(J["lsh"], J["lel"], J["lwr"]))
    rng("r elbow", ang(J["rsh"], J["rel"], J["rwr"]))
    rng("l knee", ang(J["lhip"], J["lkn"], J["lan"]))
    rng("r knee", ang(J["rhip"], J["rkn"], J["ran"]))
    rng("l hip (torso-thigh)", ang(sh, J["lhip"], J["lkn"]))
    rng("r hip (torso-thigh)", ang(sh, J["rhip"], J["rkn"]))
    rng("l arm raise (hip-shoulder-wrist)", ang(J["lhip"], J["lsh"], J["lwr"]))
    rng("r arm raise (hip-shoulder-wrist)", ang(J["rhip"], J["rsh"], J["rwr"]))
    rng("torso above horizontal", incl(sh - hp))
    rng("body line shoulder-hip-ankle", ang(sh, hp, an))
    w = np.linalg.norm(J["lan"] - J["ran"], axis=1) / np.linalg.norm(J["lhip"] - J["rhip"], axis=1)
    pr("ankle width / hip width min / max", f"{w.min():.2f} / {w.max():.2f}", "{}")
