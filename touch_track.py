# Line up a touch log from recorder/touch-recorder.html with the video it was filmed in, and write the touch track:
# for every video frame, which fingers touch the screen and where (CSS pixels of the phone page, the same space the
# replay uses). The sync mark is the white flash: the green screen turns white for 0.2 s at t = 0 of the log, so the
# first frame where the green disappears is t = 0.
# Usage: .venv/bin/python touch_track.py VIDEO.mp4 touch-log.json OUT.track.json [--offset-ms 0]
import argparse, json
import cv2
import numpy as np
from composite_video import frames

def green_amount(f):
    b, g, r = [f[:, :, i].astype(int) for i in range(3)]
    return int(((g - np.maximum(r, b)) > 40).sum())

def white_amount(f):
    return int((f.min(axis=2) > 200).sum())

ap = argparse.ArgumentParser()
ap.add_argument("video"); ap.add_argument("log"); ap.add_argument("out")
ap.add_argument("--offset-ms", type=float, default=0, help="nudge the sync by hand if a check shows the touches early or late")
a = ap.parse_args()

log = json.load(open(a.log))
cap = cv2.VideoCapture(a.video); fps = cap.get(cv2.CAP_PROP_FPS) or 30; cap.release()
greens, whites = [], []
for f in frames(a.video):
    greens.append(green_amount(f)); whites.append(white_amount(f))
greens = np.array(greens); whites = np.array(whites)
n = len(greens)

# The flashes: the green screen (countdown, or the take) goes away and a white patch of about the same size takes its
# place. One at Start (t = 0); one at Stop (t = end_flash_ms), for a take whose filming began after Start.
ref = np.median(greens[greens > 0.2 * greens.max()]) if greens.max() > 0 else 0
cands = [i for i in range(1, n) if greens[i - 1] > 0.5 * ref and greens[i] < 0.3 * ref and whites[i] - whites[i - 1] > 0.3 * ref]
end_ms = log["meta"].get("end_flash_ms")
flash = None
if cands and (end_ms is None or cands[0] / fps < 0.5 * end_ms / 1000):
    flash = cands[0]
elif cands and end_ms is not None:
    flash = int(round(cands[-1] - end_ms * fps / 1000))
    print(f"no start flash in the video; synced on the end flash at frame {cands[-1]}")
if flash is None:
    raise SystemExit("no white flash found: film from before Start (or until after Stop), or pass the flash frame by hand")
print(f"log t = 0 at frame {flash} ({flash / fps:.2f} s)")

# Touch state at each frame time: replay the events in order.
events = sorted(log["events"], key=lambda e: e["t"])
active, k, track = {}, 0, []
for i in range(n):
    t_ms = (i - flash) * 1000 / fps - a.offset_ms
    while k < len(events) and events[k]["t"] <= t_ms:
        e = events[k]; k += 1
        if e["type"] in ("down", "move"):
            active[e["id"]] = (e["x"], e["y"])
        else:
            active.pop(e["id"], None)
    track.append({"frame": i, "t_ms": round(t_ms, 1), "touches": [{"id": tid, "x": x, "y": y} for tid, (x, y) in active.items()]})

out = {"video": a.video, "fps": fps, "flash_frame": flash, "screen_css": log["meta"]["screen_css"],
       "device_pixel_ratio": log["meta"]["device_pixel_ratio"], "events": events, "frames": track}
json.dump(out, open(a.out, "w"))
touched = sum(1 for t in track if t["touches"])
print(f"{n} frames, {touched} with a finger on the glass -> {a.out}")
