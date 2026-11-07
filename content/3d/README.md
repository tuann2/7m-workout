# 3D Exercise Clips

Sources and scripts for the exercise illustration clips: one rigged 3D character, motion
authored as joint rotations, rendered in Blender. Product rules for the clips are in
[docs/product/content.md](../../docs/product/content.md); sources and licences in
[decision 0003](../../docs/decisions/0003-content-sources-and-copyright.md).

## Layout

| Path | Contents |
| --- | --- |
| `character/source/` | Front and back pictures the character was built from (made by the owner with Google Gemini) |
| `character/character_rigged.glb` | The character: Pixal3D mesh, AssetFurnace Finish, SkinTokens rig (52 bones) |
| `character/provenance.json` | Hashes, tools, versions, settings and licences for the character |
| `clips.json` | One entry per exercise clip: motion script, camera view, poster frame, mirror, J&J reference file |
| `scripts/` | Character build, motion, render and measurement scripts |
| `out/` | Generated files (git-ignored) |

## Tools (outside the repository)

| Tool | Used for | Install |
| --- | --- | --- |
| [AssetFurnace](https://github.com/Bingeljell/image-to-3dlab) v0.5.7 | Character build, retargeting | Clone the `v0.5.7` tag to `~/tools/image-to-3dlab`. That tag has no `pyproject.toml`: make the venv with `uv venv --python 3.11 .venv` and `uv pip install --python .venv/bin/python -r requirements.lock`. Then `scripts/bootstrap_pixal3d.py --yes`, `scripts/bootstrap_pixal3d.py --multiview --weights-only --yes` and `scripts/bootstrap_autorig.py --yes` (about 18 GB in total). Pixal3D compiles with Metal and needs full Xcode, `ninja` and `cmake` |
| Blender 4.2+ | Rendering | Tested with 5.2.3 |
| ffmpeg | Encoding | Tested with 8.1.2 |
| MediaPipe | Motion from a video (optional) | A separate Python 3.11 venv with `mediapipe opencv-python-headless numpy scipy`; model `pose_landmarker_heavy.task` from Google's MediaPipe model storage at `~/tools/mediapipe/` |

Set `ASSETFURNACE_DIR` and `MEDIAPIPE_POSE_MODEL` if the tools live elsewhere. AssetFurnace
sends a daily usage ping unless `DO_NOT_TRACK=1` is set; `build_character.sh` sets it.

## Make the clips

Run from `content/3d/` with AssetFurnace's Python (`PY=~/tools/image-to-3dlab/.venv/bin/python`):

```bash
$PY scripts/make_clips.py                 # every clip in clips.json
$PY scripts/make_clips.py plank squat     # some of them
```

For each clip it runs the motion script, retargets (`retarget.py`), renders with Cycles
and writes `out/clips/<id>.mp4` and `out/clips/<id>.jpg` (poster). Format, from
[decision 0006](../../docs/decisions/0006-exercise-clip-format-and-review.md): portrait
540x960, 30 fps, H.264, no audio, one flat background colour (`#E3E4E6`, `BG_COLOR`) with
only the character and its contact shadow (the floor is a shadow catcher), light level
matched to the source photo. A clip takes about one second per frame on an M4 Pro.
Clips marked `"mirror": true` (one-sided exercises) also get `<id>-mirror.mp4/.jpg`, the
same clip flipped left-right, for the other side. Work files and an eight-frame contact
sheet stay in `out/work/<id>/`.

Each motion script prints checks: planted hands and feet should drift under a few
millimetres and no joint should go below the floor.

Views (fixed, so every clip of a kind is filmed the same way; the distance is fitted so
the whole movement stays in the frame):
- `floor`: from the character's left, 55 degrees toward the head, 28 degrees up. Floor
  motions put the head on the character's forward axis (+Z).
- `side`: from the character's left, 5 degrees up: the body line seen straight on, for
  holds like the plank.
- `stand`: from the front, 35 degrees toward the character's left, 8 degrees up.

## Retargeting

`retarget.py` uses AssetFurnace's bone mapping and frame maths, and changes its rest
alignment, which only swings each limb bone to point like SOMA's:
- Arm roll: SOMA's T-pose has the palms down, this character was built with them forward.
  The roll measured by `rest_offsets.py` (about +78 and -61 degrees) turns the whole arm,
  so the wrist does not twist (a hand-only roll pinched the wrists thin).
- Feet keep the character's own flat rest, and each sole is then levelled on the
  standing frame (ankle skin follows the shin too).
- Grounding: every frame, contacts the motion puts on the floor (shoes, hands, forearms)
  are made to touch it; frames without contact (a hop) follow their neighbours. When the
  feet and the hands or forearms should both touch, the body is also tipped about the
  lowest contact (up to about 3 degrees), because the character's limbs are not SOMA's
  length: in the plank the forearms hovered about 4 cm up before this.
- Arm clearance (meant for preset moves) is off.

## Review

Every clip is reviewed before it is accepted
([decision 0006](../../docs/decisions/0006-exercise-clip-format-and-review.md)):

```bash
$PY scripts/review_clip.py                # every clip with a render
$PY scripts/review_clip.py push-up
```

It writes `out/review/<id>/report.md` with the J&J comparison (`compare.png`),
measurements of both (`metrics.txt`), hand and foot close-ups (`closeup.png`, from
`render_closeup.py`) and shoe contact (`contact.txt`, from `shoe_contact.py`), plus the
checks to tick. Record the result in the clip's `review` entry in `clips.json`.

One clip by hand:

```bash
$PY scripts/make_soma_tpose.py out/soma_tpose.npy
$PY scripts/motion_pushup.py out/soma_tpose.npy out/push-up.npz
scripts/retarget_render.sh character/character_rigged.glb out/push-up.npz out/push-up [--stand]
# retarget only: <SkinTokens venv python> scripts/retarget.py character/character_rigged.glb out/push-up.npz out/push-up.glb
```

## Motion

Every motion is a `.npz` in the SOMA-77 format that AssetFurnace's
`scripts/kimodo_retarget.py` reads: world rotations per joint relative to the SOMA T-pose,
the hips track, and a standing T-pose as frame 0. Y is up, +X is the character's left,
+Z is forward.

| Script | Exercise | Notes |
| --- | --- | --- |
| `motion_pushup.py` | Push-Up | One rep per 3.1 s loop; hands 1.5 shoulder widths, elbows about 60 degrees from the torso, chest near the floor |
| `motion_mountain_climbers.py` | Mountain Climbers | Running style, legs half a cycle apart, hips level with the shoulders, 0.43 s per leg switch |
| `motion_squat.py` | Squat | Stand, down, hold, up, stand in 4.3 s; arms reach forward, torso leans about 45 degrees |
| `motion_jumping_jacks.py` | Jumping Jacks | Two cycles in 1.93 s; feet 0.7 to 2.9 hip widths, arms to about 165 degrees, turned palm-up so the elbows bend the way the joint allows (hands flare out at the sides, come in over the head), relaxed fingers, small hop |
| `motion_plank.py` | Plank | Forearm plank with the hands clasped, held for a 4 s loop, slow breath in the mid back (forearms do not move) |
| `motion_side_plank.py` | Side Plank | Right forearm, body raised 15 degrees, top hand on the hip; the other side is the mirrored clip |
| `motion_wall_sit.py` | Wall Sit (`one-leg`) | Thighs level, arms crossed, wall prop; `one-leg` holds the right leg out |
| `motion_ab_crunch.py` | Abdominal Crunch | Knees 76 degrees, shoulders curl up with arms toward the knees, 3.2 s |
| `motion_high_knees.py` | High Knees | 0.43 s per drive, thigh to hip height, arms pumping, small hop |
| `motion_lunge.py` | Lunge | Forward lunge, alternating, hands on the hips, 5.6 s per rep |
| `motion_pushup_rotation.py` | Push-Up and Rotation | Push-up, then a straight-arm side plank with the top arm up, both sides |
| `motion_step_up.py` | Step-Up | Onto a chair prop and down, leading leg alternates, 5 s per step-up |
| `motion_triceps_dip.py` | Triceps Dip (`one-leg`) | Hands on a chair prop behind, heels down, elbows 150 to 92 degrees |
| `motion_pushup_family.py` | Push-up variations | `kneeling`, `kneeling-staggered`, `staggered`, `diamond`, `one-leg`, `power`, `spiderman`, `grasshopper`, `decline`, `chair-assist`, `advanced-bird-dog`, `bird-dog-pushup` |
| `motion_hindu_pushup.py` | Hindu Push-Up (`dog-grasshopper`) | Downward dog, swoop, upward dog; `dog-grasshopper` adds knee drives from the plank |
| `motion_chair_pike.py` | Chair Pike Push-Up | Toes on a chair, hips piked about 115 degrees |
| `motion_plank.py kneeling` | Kneeling Plank | Forearm plank on the knees |
| `motion_side_plank_family.py` | Side plank variations | `full` (star), `kneeling`, `crunch` |
| `motion_bird_dog.py` | Bird Dog | On hands and knees, opposite arm and leg reach, 5.9 s per side |
| `motion_floor_family.py` | Floor work | `superman`, `swimmer`, `bicycle-crunch`, `scissor-kicks`, `windscreen-wipers`, `reverse-crunch-hug`, `v-sit-twist`, `one-leg-bridge`, `reverse-plank` |
| `motion_warmup_family.py` | Warm-up and stretch (proposed) | `head-rolls`, `shoulder-rolls`, `arm-circles`, `arm-swings`, `torso-twists`, `hip-circles`, `knee-hugs`, `hamstring-stretch`, `quad-stretch`, `overhead-reach`, `chest-opener`, `triceps-stretch`, `shoulder-stretch`; marked `proposed` in `clips.json` until the list is approved |
| `motion_legs_family.py` | Standing work | One-leg squats and hops, deadlift, lunges, split squats, chair squats, marching, rope skip, boxing, skater, hops, shuffles, drop-and-touch, burpees, squat thrusts, long jumps |

Families take the variant as a third argument (`motionArgs` in `clips.json`). `body.py`
holds the shared building blocks (eased key poses, arm and hand placement, relaxed
fingers, stances); each key pose and tempo is set from the reference video's
measurements (`form_metrics.py generic` for exercises without their own measure).
Motions may declare which parts touch the floor per frame (`contacts`), which
`retarget.py` then grounds exactly. Props (`props.py`): a wall or a chair placed where the
body touches it at a given frame; a clip's `camera` adds view tweaks.

Settings are environment variables at the top of each script. New scripts use the helpers
in `soma.py` (rotations, forward kinematics, two-bone IK for arms and legs, saving, and
the checks); the first three predate it. Planted hands and feet are solved with IK and
checked every frame.

Motion from a self-recorded video: `extract_pose.py` (MediaPipe venv) writes per-frame
landmarks, `mp_to_soma.py` turns them into a motion (`--anchor hands` for floor work,
`--flat-feet`, `--head-blend 0.5`, `--level`, `--loop-blend 4`). Single-camera capture
gets depth wrong, so check form against the reference before using it.

## Checking form against the J&J videos

The J&J videos are a technique reference only (decision 0003): measure, then tune the
keyframes. Nothing from the XAPK enters the repository. Extract the XAPK outside the
repository, run `extract_pose.py` on the J&J clip, then compare:

`form_metrics.py` knows `pushup`, `climber`, `squat`, `plank`, `side-plank` and `jacks`.

```bash
$PY scripts/form_metrics.py pushup mp  /path/outside/repo/pushup_pose.npz
$PY scripts/form_metrics.py pushup soma out/push-up.npz out/soma_tpose.npy
$PY scripts/compare_rows.py out/compare_pushup.png 6 "J&J=/path/outside/repo/pushup.mp4" "3D=out/push-up/clip.mp4"
```

`form_metrics.py` prints only summary numbers (tempo, joint-angle extremes, ratios).
MediaPipe's 3D points are centred on the hips, so hip height and hop height read zero for
a J&J clip, and clips filmed from the side give approximate depth-dependent numbers.

## Rebuilding the character

```bash
scripts/build_character.sh character/source/front.png character/source/back.png out/character
```

About 7 minutes on an M4 Pro (24 GB). The silhouette check should report an overlap of
about 0.85 or more. Rigging is not bit-for-bit repeatable, so a rebuilt character needs a
new review (decision 0006) before it replaces the committed one. `rest_offsets.py` prints
the new character's arm roll and foot tilt; `retarget.py` uses them automatically.
Picture requirements are in the plan's "Minh hoạ" section.
