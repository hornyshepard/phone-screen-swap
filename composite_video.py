# Put an app screen onto the green phone screen of a video, frame by frame. The corners are found in every frame and
# smoothed over a few frames, so the screen stays stuck to the phone while the hand moves or the person walks.
# The screen is a screen recording (video) or a picture; a picture taller than the screen scrolls:
#   --scroll finger   the content moves with the thumb: where the thumb covers the green and moves up, the feed moves up
#                     by the same amount (measured on the screen itself), then glides on a little, like a real flick
#                     (--gain N makes the feed move N times the thumb, when a generated thumb barely moves)
#   --scroll swipes   N eased flicks spread over the clip (no finger needed, e.g. an animated still)
#   --scroll none     the top of the picture stays
# Usage: .venv/bin/python composite_video.py GREEN_VIDEO SCREEN OUT.mp4 [--scroll finger|swipes|none] [--swipes 3]
#        [--look filmed|none] [--turn N]
import argparse, subprocess, sys
import cv2
import numpy as np
from composite import green_mask, corners, filmed_look

def frames(path):
    cap = cv2.VideoCapture(path)
    while True:
        ok, f = cap.read()
        if not ok:
            break
        yield f

def same_order(q, prev):
    # Keep corner 0 on the same corner as the frame before: try the four rotations, keep the nearest.
    if prev is None:
        return q
    return min((np.roll(q, -k, axis=0) for k in range(4)), key=lambda r: np.abs(r - prev).sum())

def smooth(qs, r=2):
    # Moving average over 2r+1 frames, skipping frames where no screen was found.
    out = []
    for i in range(len(qs)):
        win = [qs[j] for j in range(max(0, i - r), min(len(qs), i + r + 1)) if qs[j] is not None]
        out.append(np.mean(win, axis=0) if win and qs[i] is not None else None)
    return out

def screen_size(qs, w):
    # The screen's height for a given width, from the median shape of the green quad.
    ratios = [(np.linalg.norm(q[3] - q[0]) + np.linalg.norm(q[2] - q[1])) / (np.linalg.norm(q[1] - q[0]) + np.linalg.norm(q[2] - q[3])) for q in qs if q is not None]
    return int(w * float(np.median(ratios)))

def finger_offsets(masks, qs, w, h, gain=1.0):
    # Where the thumb covers the green, follow its centre in screen pixels; its upward moves scroll the feed.
    off, v, out, last = 0.0, 0.0, [], None
    for m, q in zip(masks, qs):
        y = None
        if q is not None:
            quad = np.zeros_like(m); cv2.fillPoly(quad, [q.astype(np.int32)], 255)
            occ = cv2.erode(cv2.bitwise_and(quad, cv2.bitwise_not(m)), np.ones((5, 5), np.uint8))
            if occ.sum() / 255 > 0.01 * quad.sum() / 255:
                ys, xs = np.nonzero(occ)
                Hinv = cv2.getPerspectiveTransform(q, np.float32([[0, 0], [w, 0], [w, h], [0, h]]))
                p = cv2.perspectiveTransform(np.float32([[[xs.mean(), ys.mean()]]]), Hinv)[0, 0]
                # Use the top edge of the thumb, not its centre: the centre shifts as more of the thumb comes in.
                top = cv2.perspectiveTransform(np.float32([[[xs[ys.argmin()], ys.min()]]]), Hinv)[0, 0]
                y = float(top[1]) if 0 <= p[1] <= h else None
        if y is not None and last is not None:
            v = last - y
            off += gain * max(v, 0)  # only upward drags scroll down the feed
        else:
            v *= 0.88  # glide after the thumb lets go
            off += gain * max(v, 0)
        last = y
        out.append(off)
    return out

def swipe_offsets(n, count, travel):
    # count eased flicks, each over 40% of its slot, resting in between.
    out, slot = [], n / count
    for i in range(n):
        k, t = divmod(i, slot)
        t = min(1.0, t / (0.4 * slot))
        e = 1 - (1 - t) ** 3
        out.append((min(k, count - 1) + (e if k < count else 1)) * travel)
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video"); ap.add_argument("screen"); ap.add_argument("out")
    ap.add_argument("--scroll", default="finger", choices=["finger", "swipes", "none"])
    ap.add_argument("--swipes", type=int, default=3)
    ap.add_argument("--gain", type=float, default=1.0, help="finger scroll: feed pixels per thumb pixel (an AI thumb often moves too little)")
    ap.add_argument("--look", default="filmed", choices=["none", "filmed"])
    ap.add_argument("--turn", type=int, default=0)
    a = ap.parse_args()

    cap = cv2.VideoCapture(a.video); fps = cap.get(cv2.CAP_PROP_FPS) or 30; cap.release()
    masks, qs, prev = [], [], None
    for f in frames(a.video):
        try:
            m = green_mask(f, strict=False)
            q = same_order(np.roll(corners(m), -a.turn, axis=0), prev); prev = q
        except SystemExit:
            m, q = np.zeros(f.shape[:2], np.uint8), None
        masks.append(m); qs.append(q)
    if not any(q is not None for q in qs):
        sys.exit("no green screen in any frame")
    qs = smooth(qs)
    print(f"{len(qs)} frames, screen found in {sum(q is not None for q in qs)}")

    video_screen = a.screen.lower().endswith((".mp4", ".mov", ".m4v", ".webm"))
    if video_screen:
        shots = list(frames(a.screen))
        sw = shots[0].shape[1]; sh = shots[0].shape[0]
    else:
        pic = cv2.imread(a.screen)
        sw = pic.shape[1]; sh = screen_size(qs, sw)
        room = max(0, pic.shape[0] - sh)
        if a.scroll == "finger":
            offs = finger_offsets(masks, qs, sw, sh, a.gain)
        elif a.scroll == "swipes":
            offs = swipe_offsets(len(qs), a.swipes, min(room / a.swipes, 0.6 * sh))
        else:
            offs = [0] * len(qs)
        offs = [int(min(room, o)) for o in offs]
        print("scroll", offs[0], "->", offs[-1], "of", room, "px")

    h0, w0 = masks[0].shape
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w0}x{h0}", "-r", str(fps), "-i", "-",
                            "-i", a.video, "-map", "0:v", "-map", "1:a?", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-shortest", a.out],
                           stdin=subprocess.PIPE)
    for i, f in enumerate(frames(a.video)):
        q = qs[i] if i < len(qs) else None
        if q is not None:
            scr = shots[min(i, len(shots) - 1)] if video_screen else pic[offs[i]:offs[i] + sh]
            if a.look == "filmed":
                scr = filmed_look(scr)
            hh, ww = scr.shape[:2]
            H = cv2.getPerspectiveTransform(np.float32([[0, 0], [ww, 0], [ww, hh], [0, hh]]), q)
            warped = cv2.GaussianBlur(cv2.warpPerspective(scr, H, (w0, h0), flags=cv2.INTER_AREA), (0, 0), 0.6)
            m = masks[i]
            alpha = cv2.GaussianBlur(cv2.dilate(m, np.ones((3, 3), np.uint8)), (0, 0), 1.2).astype(np.float32)[..., None] / 255
            f = (warped * alpha + f * (1 - alpha)).astype(np.uint8)
            band = cv2.dilate(m, np.ones((25, 25), np.uint8)) > 0
            b, g, r = cv2.split(f); lim = np.maximum(r, b)
            f = cv2.merge([b, np.where(band & (g > lim), ((g.astype(int) + lim) // 2).astype(np.uint8), g), r])
        enc.stdin.write(f.tobytes())
    enc.stdin.close(); enc.wait()
    print(a.out)

if __name__ == "__main__":
    main()
