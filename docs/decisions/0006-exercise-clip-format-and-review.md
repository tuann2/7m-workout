# 0006 Exercise Clip Format And Review

Date: 2026-11-06

## Status

Accepted

## Context

The first exercise clips were reviewed by the owner on 2026-11-06. Three faults were
visible only up close: wrists pinched thin (a 180 degree hand-only twist), palms facing
the wrong way, and shoes tilted so the character stood on its heels. The owner also asked
for a plain background without the floor line and for portrait clips so the character is
bigger. Every later clip must meet the same bar, so the format and the review are fixed
here.

## Decision

Format of every exercise clip (product side in
[content.md](../product/content.md)):

- Portrait 540x960, 30 fps, H.264, no audio, a seamless loop, with a poster image.
- One flat background colour (`#E3E4E6`). Only the character and its contact shadow are
  drawn: no floor plane, horizon or line across the picture.
- Fixed camera per kind of exercise (`floor`, `side`, `stand`; `content/3d/clips.json`), with the
  distance fitted so the whole movement stays inside the frame.
- Light level matched to the character's source photo (cloth values within about 10%).

Review of every clip, after every re-render, before it is accepted:

1. Technique against the J&J reference video of the same exercise
   ([decision 0003](0003-content-sources-and-copyright.md): reference only): frames side
   by side at equal loop fractions, and the summary measurements (tempo, joint-angle
   ranges, hand and foot placement). Every difference is fixed or explained.
2. Close-up of hands and feet at several frames (start, extremes, middle): wrists keep
   their natural thickness, palms face the way the technique needs, shoes sit flat and
   touch the floor while planted (heel and toe within a few millimetres), nothing goes
   through the floor, no torn or stretched mesh.
3. Automatic checks: planted hands and feet drift under a few millimetres, no joint
   below the floor, measured shoe contact.
4. The owner watches the clip and approves it.

The review result of each clip is recorded in `content/3d/clips.json` (`review`).

## Alternatives Considered

1. Landscape 960x540 with a visible floor: the original proposal. The character filled
   about a third of the width and the floor line split the picture.
2. Transparent clips laid on the app's own background: depends on alpha video support
   on both platforms; a flat colour baked in is simpler.

## Consequences

Positive:

- Faults like the pinched wrists are caught before a clip reaches the owner.
- The character is about 1.4 times bigger in floor work and fills the frame in
  standing work.

Tradeoffs:

- Rendering with Cycles (needed for the shadow-only floor) takes about one second per
  frame instead of a fraction of a second.
- A lying body in a portrait frame leaves empty space above it; the floor camera stays
  at the side so the body line and depth remain readable.

## Follow-Up

- Product spec: clip format in `docs/product/content.md`.
- Review tooling: `content/3d/scripts/review_clip.py`.
