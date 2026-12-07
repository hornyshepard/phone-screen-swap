# Phone screen swap with the touch track

Show an app or a web page on a real phone in a real video, with the finger and the screen always in sync.

The idea: the phone in the shot shows a green page that **logs every touch** (where and when). Later the **real page** gets
exactly the same touches in headless Chrome and is recorded, and that recording is keyed onto the green phone. The screen
is never animated by hand, so it cannot move differently from the finger. The full design is in `SYSTEM.md`.

## Setup (once, on a Mac with Apple silicon)
Needs python3, Node 22+, ffmpeg (`brew install ffmpeg`), git and Google Chrome.
```bash
./setup.sh
```
It installs the Python tools and CorridorKey, the neural keyer (~1.3 GB with its model).

## Film a take
1. On the Mac: `python3 recorder/serve.py`. It prints an address such as `http://192.168.1.20:8860/`.
2. On the phone in the shot (same Wi-Fi), open that address. Any browser works, Telegram's built-in one too.
   Screen brightness at maximum, auto-lock off.
3. **Start the camera first.** Then tap Start · 15 s (or 30 / 60). Countdown, white flash, green screen with 4 small X marks.
4. The person uses the phone for real: scroll, swipe, tap.
5. It stops by itself with a second white flash and shows "Saved on the Mac ✓". The log is in `recorder/logs/`.
   **Stop the camera after that flash.**

For a good shot: the whole phone screen in the frame (no cut corners), the phone does not turn or flip, and the phone is close to the camera.

## Make the clip
```bash
./make_clip.sh FILMED.mov recorder/logs/touch-log-....json https://the-page-to-show.com out/take1.mp4
```
1. `touch_track.py` finds the white flash and lines up the touches with the video frames.
2. `replay.mjs` replays the touches on the real page and prints a **sync report**: how far the page moved against the finger, plus the delay it corrected.
3. `composite_ck.py` puts the page onto the phone. It takes about 1 s per frame.

Work files go to `work/`, clips to `out/`.

## Check before a clip goes out
- Sync report: no frames where the finger drags and the page stands still (or the reverse), except momentum after a flick.
- Watch the clip at full size, frame by frame, where the finger moves.
- Never run Kling or another video-to-video model after compositing: it redraws the fingers and breaks the sync.

## Other tools (older, optional, some paid)
They live in the repo root. `composite.py` handles a photo, `composite_video.py` is version 1 of the video swap, and
`swipe_screen.py` builds a gallery swipe. `green.py`, `gen_scene.py` and `kling.py` are paid (Cloudflare / Replicate);
their keys go in `.env` (copy `.env.example`). Always look at the estimate before a paid run (`--dry`).

## Not done yet
- Not tested end to end on a real filmed take.
- Replay into a native iOS app (iOS Simulator) is not built. Today the screen must be a web page or a web prototype.

The Claude Code skill is in `.claude/skills/phone-screen-swap/`.
