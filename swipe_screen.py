# Build a screen recording that answers the finger of a green clip: every time the finger swipes left over the screen,
# the gallery on the page slides to the next picture, starting when the finger starts and lasting as long as it moves.
# The pages are screenshots of the same page with the gallery on picture 1, 2, 3...; the part that differs between
# them is the gallery, and only that part slides. An iPhone status bar goes on top.
# Usage: .venv/bin/python swipe_screen.py GREEN.mp4 OUT.mp4 PAGE1.png PAGE2.png ... [--min-dx 20]
import argparse, subprocess
import cv2
import numpy as np
from composite import green_mask
from composite_video import frames
from composite_ck import side_lines_corners, rough_quad

def status_bar(page):
    W = page.shape[1]; h = int(W * 0.1375)
    bar = np.zeros((h, W, 3), np.uint8); bar[:] = page[h + 5, 5]
    lum = bar[0, 0].mean(); ink = (20, 20, 20) if lum > 140 else (255, 255, 255)
    s = W / 1179
    cv2.putText(bar, "9:41", (int(150 * s), int(118 * s)), cv2.FONT_HERSHEY_SIMPLEX, 1.6 * s, ink, int(4 * s), cv2.LINE_AA)
    x = W - int(250 * s)
    for i, hh in enumerate([16, 24, 32, 40]):
        cv2.rectangle(bar, (x + int(i * 20 * s), int((104 - hh) * s)), (x + int((i * 20 + 12) * s), int(104 * s)), ink, -1)
    cv2.rectangle(bar, (W - int(150 * s), int(66 * s)), (W - int(70 * s), int(106 * s)), ink, int(4 * s))
    cv2.rectangle(bar, (W - int(142 * s), int(74 * s)), (W - int(92 * s), int(98 * s)), ink, -1)
    return np.vstack([bar, page[:-h]])

def finger_x(path):
    xs, widths = [], []
    for f in frames(path):
        m = green_mask(f, strict=False); q = side_lines_corners(m, rough_quad(m))
        if q is None:
            xs.append(np.nan); continue
        widths.append(float(np.linalg.norm(q[1] - q[0])))
        quad = np.zeros_like(m); cv2.fillPoly(quad, [q.astype(np.int32)], 255)
        occ = cv2.erode(((quad > 0) & (m == 0)).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
        xs.append(float(np.nonzero(occ)[1].min()) if occ.sum() > 0.01 * (quad > 0).sum() else np.nan)
    return np.array(xs), float(np.median(widths))

def swipes(x, fps, min_dx):
    # Leftward moves of the fingertip: runs of frames where it goes left, kept if they cover min_dx pixels.
    xs = np.copy(x); good = ~np.isnan(xs)
    xs[~good] = np.interp(np.flatnonzero(~good), np.flatnonzero(good), xs[good]) if good.any() else 0
    xs = np.convolve(xs, np.ones(5) / 5, mode="same")
    v = np.diff(xs, prepend=xs[0])
    out, i = [], 0
    while i < len(v):
        if v[i] < -0.4:
            j = i
            while j < len(v) and v[j] < 0.2:
                j += 1
            if xs[i] - xs[j - 1] >= min_dx:
                out.append((i, max(j, i + int(0.3 * fps))))
            i = j
        else:
            i += 1
    return out

ap = argparse.ArgumentParser()
ap.add_argument("green"); ap.add_argument("out"); ap.add_argument("pages", nargs="+")
ap.add_argument("--min-dx", type=float, default=20)
a = ap.parse_args()
pages = [status_bar(cv2.imread(p)) for p in a.pages]
pages = [p[: p.shape[0] // 2 * 2, : p.shape[1] // 2 * 2] for p in pages]  # the encoder needs even sizes
H, W = pages[0].shape[:2]
diff = np.max([np.abs(pages[0].astype(int) - p.astype(int)).sum(2) for p in pages[1:]], axis=0) > 30
ys, xs = np.nonzero(diff)
by0, by1 = ys.min(), ys.max() + 1
bx0, bx1 = int(xs.min()), int(xs.max()) + 1  # only the gallery box slides, the page around it stays
cap = cv2.VideoCapture(a.green); fps = cap.get(cv2.CAP_PROP_FPS) or 30; n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)); cap.release()
fx, screen_w = finger_x(a.green)
snap = int(round(0.35 * fps))  # after the finger lets go, the picture finishes the move by itself
sw = swipes(fx, fps, a.min_dx)[: len(pages) - 1]
good = ~np.isnan(fx); fxs = np.interp(np.arange(len(fx)), np.flatnonzero(good), fx[good])
fxs = np.convolve(fxs, np.ones(5) / 5, mode="same")
print("swipes at", [(round(s / fps, 2), round(e / fps, 2)) for s, e in sw])
enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(fps), "-i", "-",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "12", a.out], stdin=subprocess.PIPE)
def progress(i, s, e):
    # During the drag the picture moves exactly as far as the fingertip, measured as a share of the screen's width;
    # once the finger lets go it eases the rest of the way, like a real gallery.
    drag = lambda j: float(np.clip((fxs[s] - fxs[j]) / screen_w, 0, 0.9))
    if i < e:
        return drag(i)
    t = min(1.0, (i - e + 1) / snap); p0 = drag(e - 1)
    return p0 + (1 - p0) * (1 - (1 - t) ** 3)

for i in range(n):
    k = sum(1 for s, e in sw if i >= e + snap)
    f = pages[min(k, len(pages) - 1)].copy()
    for s, e in sw:
        if s <= i < e + snap and k + 1 < len(pages):
            p = progress(i, s, e)
            cur, nxt = pages[k][by0:by1, bx0:bx1], pages[k + 1][by0:by1, bx0:bx1]
            w = bx1 - bx0; d = int(p * w)
            f[by0:by1, bx0:bx1] = np.hstack([cur, nxt])[:, d:d + w]
            if p > 0.5:
                box = f[by0:by1, bx0:bx1].copy(); f = pages[k + 1].copy(); f[by0:by1, bx0:bx1] = box
    enc.stdin.write(f.tobytes())
enc.stdin.close(); enc.wait()
print(a.out)
