# Version 2 of the video swap (13 Nov, after "not real, badly framed"): the hand and the phone are cut out by
# CorridorKey (external/CorridorKey, installed by setup.sh, a neural keyer that keeps soft finger edges, motion blur, the notch and the
# rounded corners), the screen's corners come from straight lines fitted along its four sides (a thumb over one corner
# no longer skews it), the screen's brightness comes from the green itself (the green was a lit screen in that room),
# and the screen's light spills onto the finger edges. Run with CorridorKey's own environment:
#   cd external/CorridorKey && uv run python ../../composite_ck.py GREEN.mp4 SCREEN OUT.mp4
#      [--scroll finger|swipes|none] [--gain 1] [--turn N] [--seconds S]
# SCREEN is a picture (a tall one scrolls) or a screen recording. About 1 s a frame on an M4 Max.
import argparse, os, subprocess, sys
import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.getcwd())
from composite import green_mask
from composite_video import frames, same_order, smooth, screen_size, swipe_offsets

def side_lines_corners(mask, rough):
    # Fit a line along each side of the rough quad, using only contour points close to that side and away from
    # its rounded ends, then intersect neighbouring lines. Points pushed inward by a finger are too far to count.
    cnt = max(cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0], key=cv2.contourArea).reshape(-1, 2).astype(np.float32)
    lines = []
    for i in range(4):
        a, b = rough[i], rough[(i + 1) % 4]
        d = b - a; L = np.linalg.norm(d); u = d / L; n = np.array([-u[1], u[0]])
        rel = cnt - a
        t = rel @ u; dist = np.abs(rel @ n)
        pts = cnt[(t > 0.12 * L) & (t < 0.88 * L) & (dist < max(6, 0.03 * L))]
        if len(pts) < 20:
            return rough
        vx, vy, x0, y0 = cv2.fitLine(pts, cv2.DIST_HUBER, 0, 0.01, 0.01).ravel()
        lines.append((np.array([x0, y0]), np.array([vx, vy])))
    out = []
    for i in range(4):
        (p1, d1), (p2, d2) = lines[i - 1], lines[i]
        A = np.array([d1, -d2]).T
        if abs(np.linalg.det(A)) < 1e-6:
            return rough
        s = np.linalg.solve(A, p2 - p1)[0]
        out.append(p1 + s * d1)
    out = np.array(out, np.float32)
    # A corner that moved far from the rough one means a bad fit: no answer for this frame.
    return out if np.abs(out - rough).max() < 0.15 * np.linalg.norm(rough[2] - rough[0]) else None

def rough_quad(mask):
    # The smallest rotated rectangle around the green: steady from frame to frame, not pulled by the rounded corners
    # or the notch (the hull-based guess tilted the top edge). Ordered tl, tr, br, bl, top = short side nearer the top.
    cnt = max(cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0], key=cv2.contourArea)
    box = cv2.boxPoints(cv2.minAreaRect(cnt)).astype(np.float32)
    c = box.mean(0)
    box = box[np.argsort(np.arctan2(box[:, 1] - c[1], box[:, 0] - c[0]))]
    sides = [np.linalg.norm(box[i] - box[(i + 1) % 4]) for i in range(4)]
    short = [i for i in range(4) if sides[i] <= sides[(i + 1) % 4]]
    i = min(short, key=lambda k: box[k][1] + box[(k + 1) % 4][1])
    return np.roll(box, -i, axis=0)

def clean_track(qs, r=3):
    # Drop frames whose corners jump away from the median of their neighbours, fill them from the neighbours,
    # then average lightly: one bad frame can no longer shift the screen.
    arr = np.array([q if q is not None else np.full((4, 2), np.nan, np.float32) for q in qs])
    med = np.array([np.nanmedian(arr[max(0, i - r):i + r + 1], axis=0) for i in range(len(arr))])
    size = np.nanmedian(np.linalg.norm(arr[:, 2] - arr[:, 0], axis=1))
    bad = np.isnan(arr).any(axis=(1, 2)) | (np.abs(arr - med).max(axis=(1, 2)) > 0.02 * size)
    arr[bad] = med[bad]
    return [q for q in smooth(list(arr), r=2)], int(bad.sum())

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video"); ap.add_argument("screen"); ap.add_argument("out")
    ap.add_argument("--scroll", default="finger", choices=["finger", "swipes", "none"])
    ap.add_argument("--swipes", type=int, default=2); ap.add_argument("--gain", type=float, default=1.0)
    ap.add_argument("--turn", type=int, default=0); ap.add_argument("--seconds", type=float, default=0)
    ap.add_argument("--img-size", type=int, default=1024)
    a = ap.parse_args()

    cap = cv2.VideoCapture(a.video); fps = cap.get(cv2.CAP_PROP_FPS) or 30; cap.release()
    limit = int(a.seconds * fps) if a.seconds else None
    vid = [f for i, f in enumerate(frames(a.video)) if limit is None or i < limit]
    masks, qs, prev = [], [], None
    for f in vid:
        m = green_mask(f, strict=False)
        q = side_lines_corners(m, rough_quad(m))
        if q is not None:
            q = same_order(np.roll(q, -a.turn, axis=0), prev); prev = q
        masks.append(m); qs.append(q)
    qs, fixed = clean_track(qs)
    print(f"track: {len(qs)} frames, {fixed} filled from neighbours", flush=True)
    H0, W0 = vid[0].shape[:2]

    # One crop around the phone for the whole clip, so the keyer works on the phone at a good size.
    allm = np.max(np.stack(masks), axis=0)
    ys, xs = np.nonzero(allm)
    pad = int(0.25 * max(xs.max() - xs.min(), ys.max() - ys.min()))
    x0, x1 = max(0, xs.min() - pad), min(W0, xs.max() + pad)
    y0, y1 = max(0, ys.min() - pad), min(H0, ys.max() + pad)

    from CorridorKeyModule.backend import create_engine
    eng = create_engine(backend="torch", device="mps", img_size=a.img_size)

    # Screen content and scroll.
    video_screen = a.screen.lower().endswith((".mp4", ".mov", ".m4v", ".webm"))
    if video_screen:
        shots = list(frames(a.screen)); sw = shots[0].shape[1]; sh = shots[0].shape[0]
    else:
        pic = cv2.imread(a.screen); sw = pic.shape[1]; sh = screen_size(qs, sw); room = max(0, pic.shape[0] - sh)

    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W0}x{H0}", "-r", str(fps), "-i", "-",
                            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "16", "-preset", "slow", a.out], stdin=subprocess.PIPE)
    off, v, last_y = 0.0, 0.0, None
    swipes = swipe_offsets(len(vid), a.swipes, min(room / max(a.swipes, 1), 0.55 * sh)) if not video_screen and a.scroll == "swipes" else None
    rng = np.random.default_rng(3)
    blur_sigma = None
    for i, f in enumerate(vid):
        q, m = qs[i], masks[i]
        crop = f[y0:y1, x0:x1]
        mc = m[y0:y1, x0:x1]
        hint = 1 - cv2.GaussianBlur(cv2.dilate(mc, np.ones((9, 9), np.uint8)), (0, 0), 4).astype(np.float32) / 255
        r = eng.process_frame(cv2.cvtColor(crop, cv2.COLOR_BGR2RGB), hint, despill_strength=1.0, generate_comp=False)
        fg_a = np.clip(r["alpha"].squeeze(), 0, 1)
        fg = cv2.cvtColor((np.clip(r["fg"], 0, 1) * 255).astype(np.uint8), cv2.COLOR_RGB2BGR).astype(np.float32)
        # Screen alpha = not foreground, only where the green is (with a margin for soft edges).
        near = cv2.dilate(mc, np.ones((15, 15), np.uint8)) > 0
        scr_a = np.where(near, 1 - fg_a, 0).astype(np.float32)
        # Tracking crosses left as tiny foreground islands inside the screen: give them back to the screen.
        isl = ((fg_a > 0.12) & (mc > 0)).astype(np.uint8)
        n, lab, st, _ = cv2.connectedComponentsWithStats(isl)
        for k in range(1, n):
            if st[k, cv2.CC_STAT_AREA] < 0.002 * mc.sum() / 255:
                scr_a[lab == k] = 1

        # Thumb position on the screen (in screen pixels) for the finger scroll.
        if not video_screen and a.scroll == "finger":
            Hinv = cv2.getPerspectiveTransform((q - [x0, y0]).astype(np.float32), np.float32([[0, 0], [sw, 0], [sw, sh], [0, sh]]))
            quad = np.zeros_like(mc); cv2.fillPoly(quad, [((q - [x0, y0]).astype(np.float32)).astype(np.int32)], 255)
            occ = (quad > 0) & (fg_a > 0.5)
            y = None
            if occ.sum() > 0.01 * (quad > 0).sum():
                yy, xx = np.nonzero(occ); j = yy.argmin()
                y = float(cv2.perspectiveTransform(np.float32([[[xx[j], yy[j]]]]), Hinv)[0, 0, 1])
            if y is not None and last_y is not None:
                v = last_y - y; off += a.gain * max(v, 0)
            else:
                v *= 0.88; off += a.gain * max(v, 0)
            last_y = y
            o = int(min(room, off))
        elif not video_screen:
            o = int(min(room, swipes[i])) if swipes else 0

        scr = shots[min(i, len(shots) - 1)] if video_screen else pic[o:o + sh]
        # Brightness from the green: the lit green screen shows how bright the screen reads here. A white screen gives
        # off more light than a pure green one (green is about 72% of white's luminance), so white sits above it: the
        # screen is the brightest thing in a dim room, as a real one is (v2 had it at the room's level, like paper).
        gl = np.median(crop[..., 1][mc > 0]) / 255.0
        white = float(np.clip(gl / 0.72 * 0.92, 0.6, 0.97))
        s = scr.astype(np.float32) / 255
        s = 0.035 + (white - 0.035) * s ** 1.05             # lifted blacks (glass)
        # The clip's colour grade: tint the screen a little toward the room's average colour and take 15% of the
        # saturation out, so neon pink does not sit in a warm, muted shot.
        room_px = crop[(mc == 0) & ~near]
        tint = (room_px.mean(0) / room_px.mean()) ** 0.3
        s = s * tint
        luma = s.mean(2, keepdims=True); s = luma + 0.85 * (s - luma)
        s = (np.clip(s, 0, 1) * 255).astype(np.float32)
        hh, ww = s.shape[:2]
        Hm = cv2.getPerspectiveTransform(np.float32([[0, 0], [ww, 0], [ww, hh], [0, hh]]), (q - [x0, y0]).astype(np.float32))
        lay = cv2.warpPerspective(s, Hm, (crop.shape[1], crop.shape[0]), flags=cv2.INTER_AREA, borderMode=cv2.BORDER_REPLICATE)
        # The camera's softness: v2's screen was 18x sharper than the clip. Measured once on the first frame: blur
        # until the screen is no sharper than the hand and the phone right next to it.
        if blur_sigma is None:
            ring = (cv2.dilate(mc, np.ones((61, 61), np.uint8)) > 0) & (mc == 0) & (fg_a > 0.9)
            lap = lambda z: cv2.Laplacian(cv2.cvtColor(np.clip(z, 0, 255).astype(np.uint8), cv2.COLOR_BGR2GRAY), cv2.CV_64F)
            target = 1.5 * lap(crop)[ring].var()
            blur_sigma = 0.8
            while blur_sigma < 4 and lap(cv2.GaussianBlur(lay, (0, 0), blur_sigma))[mc > 0].var() > target:
                blur_sigma += 0.2
            print(f"screen blur {blur_sigma:.1f} px (hand/phone sharpness {target / 1.5:.0f})", flush=True)
        lay = cv2.GaussianBlur(lay, (0, 0), blur_sigma)
        # A lit screen glows a little, and the room shows faintly on the glass.
        lay = lay + 0.10 * cv2.GaussianBlur(lay, (0, 0), 18)
        refl = cv2.GaussianBlur(crop.astype(np.float32), (0, 0), 25)
        lay = lay + 0.05 * refl
        lay += rng.normal(0, 2.2, lay.shape).astype(np.float32)
        a3 = scr_a[..., None]
        outc = lay * a3 + fg * (1 - a3)
        # Light wrap: the screen's light on the edges of the finger and the phone frame.
        glow = cv2.GaussianBlur(lay * a3, (0, 0), 10)
        edge = np.clip(cv2.GaussianBlur(a3.squeeze(), (0, 0), 6) - a3.squeeze(), 0, 1)[..., None]
        outc = outc + 0.15 * glow * edge
        # Despill what is left on the skin next to the screen: green never above the stronger of red and blue.
        b_, g_, r_ = outc[..., 0], outc[..., 1], outc[..., 2]
        band = (cv2.dilate(mc, np.ones((61, 61), np.uint8)) > 0) & (scr_a < 0.9)
        outc[..., 1] = np.where(band, np.minimum(g_, np.maximum(r_, b_)), g_)
        # Outside the keyed area, keep the original frame untouched.
        keep = cv2.GaussianBlur(near.astype(np.float32), (0, 0), 3)[..., None]
        crop_out = outc * keep + crop.astype(np.float32) * (1 - keep)
        f = f.copy(); f[y0:y1, x0:x1] = np.clip(crop_out, 0, 255).astype(np.uint8)
        enc.stdin.write(f.tobytes())
        if i % 20 == 0:
            print(f"frame {i}/{len(vid)}", flush=True)
    enc.stdin.close(); enc.wait()
    print(a.out)

if __name__ == "__main__":
    main()
