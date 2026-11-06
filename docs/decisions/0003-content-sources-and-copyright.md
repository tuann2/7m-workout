# 0003 Content Sources And Copyright

Date: 2026-11-03

## Status

Accepted

## Context

The owner analysed the retired app's final XAPK (version 2.8.5) to understand
its features. That package contains Johnson & Johnson's videos, voice audio,
texts and code. The replacement must look and work like the original without
reusing any of it, and the repository is public.

## Decision

- No Johnson & Johnson asset is used: no video, audio, image or voice of the
  original trainer, no brand names, logos or visual identity, no workout
  descriptions, motivational lines or articles, no decompiled code.
- The XAPK file is never committed to Git, including history.
- Functional facts are reused: which exercises exist, their muscle group,
  difficulty and one-sided flag, the order of exercises, cycles and rest of the
  22 workouts, and the easy/moderate/hard counts of the Smart Workout templates.
  Workout names and descriptions and all Vietnamese names are newly written;
  names invented by J&J are replaced.
- The 7 Minute Workout method is credited to Klika and Jordan, ACSM's Health &
  Fitness Journal, 2013.
- Exercise illustrations are loop videos of an original, realistic-looking male
  3D character made in Blender with scripts. The character source is chosen by
  the 3D spike.
- Voice prompts are pre-generated audio files from an AI voice service chosen
  by a listening test.
- Every media file carries provenance in the catalog (source, license, tool,
  date). Licenses must allow redistribution in a public Apache 2.0 repository.
  Assets whose license forbids redistribution stay out of the repository; only
  rendered output is committed.

## Alternatives Considered

1. AI-generated video (for example Kling): rejected as the main path because
   form errors and character drift need review clip by clip and terms differ
   by provider. Kept as an option for making the 3D renders look more real.
2. Filming a real person: needs a performer, a consistent set and model
   releases.
3. Device text-to-speech as the main voice: Vietnamese voices are missing on
   some Android devices.

## Consequences

Positive:

- Consistent character and exact loops; clips can be re-rendered at any time.
- No per-clip generation cost.

Tradeoffs:

- A scripted 3D character may look less real than filmed or AI video.
- Motion for 72 exercises must be authored or captured.

## Follow-Up

- Done 2026-11-06, see "Character Source" below: record the chosen character source and its license after the 3D spike.
- Record the chosen voice service and its terms after the listening test.

## J&J Videos As Technique Reference (2026-11-06)

- Allowed: watching the J&J exercise videos and measuring technique from them (tempo,
  depth, joint-angle ranges, hand and foot placement) to tune the project's own
  keyframed motion. These are functional facts about how an exercise is done.
- Not allowed: using the motion itself, that is per-frame pose data captured from a J&J
  video and applied to the character.
- The XAPK and everything extracted from it, including measurement data, stay outside
  the repository.
- Tried and dropped on 2026-11-06: for a few hours the owner allowed capturing motion
  from the J&J videos. A test on push-up, mountain climber and squat gave worse form than
  the measured keyframes: single-camera 960x540 clips gave wrong depth (body folding at
  the bottom of the push-up, legs swapping in the side-view mountain climber, arms going
  sideways in the squat). The owner withdrew the permission, so the decision above
  stands unchanged.

## Character Source (2026-11-06)

The 3D spike chose an image-to-3D character over MPFB. The owner approved it after
seeing the spike renders. The app is not planned to be commercial for now.

- Source pictures: a front and a back picture of an original, AI-generated man, made by
  the owner with Google Gemini. No real person is depicted.
- Character: built locally with AssetFurnace 0.5.7 (image-to-3dlab, Apache-2.0) using
  Pixal3D for the mesh and Pixel Match for the texture, then rigged by SkinTokens (MIT).
  Clips are still rendered in Blender by script, as decided above.
- Licences, read on 2026-11-06:
  - Pixal3D code and flow weights: MIT.
  - Its bundled DINOv3 image encoder: DINOv3 License. The text neither restricts
    commercial use nor addresses outputs such as meshes or rendered video. Its
    distribution conditions apply to the DINOv3 weights, which this repository does not
    distribute.
  - Gemini pictures: under the Google Terms of Service, Google "won't claim ownership"
    of content users generate. The same terms forbid misleading others into thinking
    AI-generated content was made by a human, so the README and the about screen must
    say the character was made with AI tools.
  - AssetFurnace's Hunyuan3D route is not used: its licence excludes the EU, the UK and
    South Korea.
- The rigged character, its two source pictures and its provenance record are committed
  under `content/3d/character/` (owner's decision, 2026-11-06), so clips can be
  re-rendered from the repository alone. The scripts are in `content/3d/scripts/`.
