---
name: phone-screen-swap
description: Show an app screen or a screen recording on a real-looking phone in a photo or video, by keying a green phone screen. Use when someone wants to show a feature or a new UI "on a phone", a fake-door ad for a feature that does not exist yet, "pune ecranul pe telefon", "arată app-ul în mână", a phone mockup in a real place, a person scrolling the app, or walking with the phone. Covers stock photos and clips, AI-generated scenes, and our own footage.
---

# Phone screen swap

Asked for by Floris on 13 Nov 2026 . Everything lives in
this repo. Run the scripts from that folder with `.venv/bin/python` (OpenCV; create it with
`python3 -m venv .venv && .venv/bin/pip install opencv-python-headless numpy pillow` if missing). Keys come from
`.env` in this repo (copy `.env.example`). Always show the estimate and wait for a yes before a paid step.

## The pipeline
1. **A green source** (pick one):
   - Stock photo → `green.py ID` turns its screen green with nano-banana-pro (about 0.15 USD).
   - AI scene → `gen_scene.py ID "scene" [--place real-photo.jpg]` makes a person with a phone whose screen is already green (about 0.15 USD). `--place` keeps a real street or room.
   - Stock clip that is already green (Pixabay has many, e.g. 286637, 186539, 173479): free, use as it is.
   - Stock clip or our own footage with a normal screen → `kling.py green CLIP.mp4 OUT.mp4` (Kling V3 Omni edit, 3-10 s, about 0.17 USD/s).
2. **Motion** (for video):
   - Free: `animate_still.py GREEN.jpg OUT.mp4` gives a still a slow handheld sway.
   - `kling.py animate GREEN.jpg OUT.mp4 "what moves"`: thumb scrolling, walking with the phone (about 0.17 USD/s).
3. **The swap**: `composite.py GREEN.jpg SCREEN.png OUT.jpg` for a photo, `composite_video.py GREEN.mp4 SCREEN OUT.mp4` for a video. SCREEN is a screenshot, a tall screenshot that scrolls, or a screen recording.
   - `--scroll finger`: the feed moves with the thumb (measured where the thumb covers the green).
   - `--scroll swipes --swipes 3`: eased flicks, when no finger moves.
   - `--look filmed` (default): a filmed-screen glow; `none` for a clean screen.
   - **Use this one for video (version 2, 13 Nov):** `composite_ck.py`, run from `external/CorridorKey` with `uv run python`.
     CorridorKey cuts out the hand and phone (soft finger edges, the phone's own notch and rounded corners), corners come
     from lines fitted along the screen's sides, brightness from the green itself. Version 1 (`composite_video.py`) looked
     pasted: skewed screen, square corners, wrong light.
   - A finger that swipes sideways wants a gallery, not a scroll: `swipe_screen.py GREEN.mp4 OUT.mp4 page1.png page2.png ...`
     finds the swipes and makes a screen video where the picture follows the finger, then snaps.
   - Real pages beat made-up screens: render a page at iPhone size with headless Chrome (`--window-size=393,852
     --force-device-scale-factor=3`).
   - **Finger and screen in sync (14 Nov): read `SYSTEM.md` first.** Film with
     `recorder/touch-recorder.html` (logs every touch, white flash to sync), then `touch_track.py` → `replay.mjs`
     (the real page replays the real touches) → `composite_ck.py`. Never animate the screen on its own.
4. Optional: one more Kling video-to-video pass (only on the green plate or shots with no touch; after compositing
   it redraws the fingers and breaks the sync) on the best clip so the finger looks right (Floris's last step).

## Rules learned
- The whole screen must be inside the frame (a cut screen has no true corners; `composite.py` refuses it).
- The phone must not turn or flip during a clip; small sway and walking are fine.
- The library index is `library.json`: id, file, description, source, licence, and the green step's model and prompt.
- Seedance refuses realistic people, so video goes through Kling on Replicate. Python needs a User-Agent there
  (Cloudflare error 1010), and with little credit Replicate takes one prediction at a time (429, `kling.py` retries).
