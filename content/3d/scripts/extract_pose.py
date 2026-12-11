"""Run MediaPipe Pose Landmarker (heavy) over a video; save per-frame world landmarks.

    .venv/bin/python extract_pose.py VIDEO.mp4 OUT.npz [preview.mp4]

OUT.npz: world [T,33,3] metres (hip-centred, MediaPipe axes: x image-right, y down,
z away from camera), image [T,33,3] normalised, visibility [T,33], fps.
Frames with no person keep NaN.
"""

import os
import sys

import cv2
import mediapipe as mp
import numpy as np

video, out = sys.argv[1], sys.argv[2]
preview = sys.argv[3] if len(sys.argv) > 3 else None
# Google's pose_landmarker_heavy.task (Apache-2.0, ~30 MB), kept outside the repository.
MODEL = os.path.expanduser(os.environ.get("MEDIAPIPE_POSE_MODEL", "~/tools/mediapipe/pose_landmarker_heavy.task"))

opts = mp.tasks.vision.PoseLandmarkerOptions(
    base_options=mp.tasks.BaseOptions(model_asset_path=MODEL),
    running_mode=mp.tasks.vision.RunningMode.VIDEO,
    num_poses=1,
    min_pose_detection_confidence=0.5,
    min_tracking_confidence=0.5,
)
cap = cv2.VideoCapture(video)
fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
writer = None
world, image, vis = [], [], []
with mp.tasks.vision.PoseLandmarker.create_from_options(opts) as lm:
    t = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        res = lm.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb),
                                  int(round(t * 1000 / fps)))
        if res.pose_world_landmarks:
            w = res.pose_world_landmarks[0]
            n = res.pose_landmarks[0]
            world.append([[p.x, p.y, p.z] for p in w])
            image.append([[p.x, p.y, p.z] for p in n])
            vis.append([p.visibility for p in n])
            if preview:
                h, wd = frame.shape[:2]
                for p in n:
                    cv2.circle(frame, (int(p.x * wd), int(p.y * h)), 4, (0, 255, 255), -1)
        else:
            world.append(np.full((33, 3), np.nan))
            image.append(np.full((33, 3), np.nan))
            vis.append(np.zeros(33))
        if preview:
            if writer is None:
                h, wd = frame.shape[:2]
                writer = cv2.VideoWriter(preview, cv2.VideoWriter_fourcc(*"mp4v"), fps, (wd, h))
            writer.write(frame)
        t += 1
cap.release()
if writer:
    writer.release()
world, image, vis = np.array(world, float), np.array(image, float), np.array(vis, float)
found = ~np.isnan(world[:, 0, 0])
print(f"frames {len(world)}, with a person {found.sum()}, fps {fps:.2f}, "
      f"mean visibility {np.nanmean(vis[found]):.2f}")
np.savez(out, world=world, image=image, visibility=vis, fps=np.float32(fps))
