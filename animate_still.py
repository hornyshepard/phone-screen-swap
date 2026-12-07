# Make a short handheld clip from a still green photo, for free: a slow drift, a slight sway and breathing zoom, as if
# someone held the camera. The output is a green video for composite_video.py.
# Usage: .venv/bin/python animate_still.py GREEN_PHOTO OUT.mp4 [--seconds 6] [--fps 30]
import argparse, subprocess
import cv2
import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("photo"); ap.add_argument("out")
ap.add_argument("--seconds", type=float, default=6); ap.add_argument("--fps", type=int, default=30)
a = ap.parse_args()

img = cv2.imread(a.photo)
h, w = img.shape[:2]
w, h = w - w % 2, h - h % 2
img = img[:h, :w]
n = int(a.seconds * a.fps)
enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", str(a.fps), "-i", "-",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "14", a.out], stdin=subprocess.PIPE)
rng = np.random.default_rng(7)
ph = rng.uniform(0, 6.28, 6)
for i in range(n):
    t = i / a.fps
    # Sums of slow sines: smooth, never repeating within a few seconds, a few pixels at most.
    dx = 5 * np.sin(0.9 * t + ph[0]) + 2 * np.sin(2.3 * t + ph[1])
    dy = 4 * np.sin(0.7 * t + ph[2]) + 2 * np.sin(1.9 * t + ph[3])
    rot = 0.5 * np.sin(0.6 * t + ph[4])
    zoom = 1.06 + 0.012 * np.sin(0.4 * t + ph[5]) + 0.01 * t / a.seconds
    M = cv2.getRotationMatrix2D((w / 2, h / 2), rot, zoom)
    M[:, 2] += (dx, dy)
    enc.stdin.write(cv2.warpAffine(img, M, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT).tobytes())
enc.stdin.close(); enc.wait()
print(a.out)
