# Finger and screen always in sync: the touch track

Written 14 Nov 2026 after the frame-by-frame review of v3 and v4 (out/).

## What went wrong
- v3 animated the screen by itself and only tried to follow the finger. Measured over 462 frames:
  48 frames the finger drags and the screen stays still, 50 frames the finger moves right and nothing happens,
  11 frames the screen moves while the finger is still. When both move, the speed matches (ratio 1.0).
- The finger signal was wrong: "the leftmost pixel covered" is not the point that touches the glass, and nothing
  told touching from hovering (her hand is over the screen in all 462 frames).
- v4 (Kling after compositing) redraws the fingers and changes their path, so any sync is lost; small text gets garbled.

## The rule
The screen is never animated on its own. One **touch track** (time, x, y in screen points, down / move / up) is
the single source of truth. The screen is made by **replaying that track in the real interface**, so scroll speed,
momentum, carousel snap and taps are whatever the real UI does with that touch. The composite only places the result.

## Three ways to get the touch track
1. **Film it (exact, first choice).** The phone shows `touch-recorder.html`: full green, four small corner marks,
   and it logs every touch with its timestamp. A white flash at the start (and one at the end) syncs the log with the video.
   Someone films a person doing real gestures. Sync is exact by construction.
2. **From stock footage (estimated).** Track the fingertip point itself (optical flow on the tip, in screen
   coordinates through the homography). Contact = tip on the screen and moving along it; a person checks a strip of
   frames and corrects the down/up marks before rendering.
3. **The other way round.** Start from a real screen recording with its touches (iOS "show touches"), then generate
   the hand to match. Least control; only for AI scenes.

## Filming with the recorder (built 14 Nov, made simpler 18 Nov)
1. On the Mac: `python3 recorder/serve.py`. It prints the address to open on the phone
   (same Wi-Fi; any browser works, Telegram's in-app one too).
2. Screen brightness at maximum, auto-lock off. Start filming BEFORE Start and stop AFTER the end: the white flashes
   must be in the video. Hold the phone close to the camera: a small screen limits the quality.
3. On the phone pick the take's length (15, 30 or 60 s). Countdown, white flash, green; do the gestures for real.
4. It stops by itself with a second white flash and the log goes to the Mac by itself: `recorder/logs/`.
   Only if the Mac cannot be reached does the page offer Share / Download. Page closed? Open it again: "Save the last take".
5. `touch_track.py VIDEO.mp4 recorder/logs/touch-log-....json OUT.track.json` finds a flash (start, or the end one for
   a take filmed late) and writes the touches per frame.

## Replay
- Web pages and prototypes (built 14 Nov): `node replay.mjs OUT.track.json URL screen.mp4`. Headless Chrome at the
  phone's size gets the touches at their real moments (`Input.dispatchTouchEvent`) and records itself (screencast);
  each video frame takes the picture painted at that moment. Scroll, momentum, snaps and taps are Chrome's own.
  - New headless Chrome takes no screenshot while virtual time is paused, so this runs in real time.
  - A page with no phone viewport tag gets one (otherwise it is laid out 980 px wide and shrunk).
  - It prints a sync report: while the finger drags, how far the page moved against the finger, and the paint delay it
    corrected (2-4 frames). Test on 14 Nov (flick + slow drag on the shop): page 92-98% of the finger, 1-3 still frames
    at the start of a touch (the first ~10 px are ignored, as on a phone).
- Then `composite_ck.py GREEN.mp4 screen.mp4 OUT.mp4` (from `external/CorridorKey`, `uv run python`) puts it on the phone.
- Not yet tested end to end: it needs one take filmed with the recorder.
- The FeedMe app: iOS Simulator, the track sent as `touch_path`, the screen recorded with `simctl io recordVideo`.

## Checks before a clip goes out
- Automatic sync report: frames where the touch moves and the screen does not (and the reverse) must be 0,
  except momentum after a flick.
- Kling only before compositing (on the green plate) or on shots with no touch, never after.
