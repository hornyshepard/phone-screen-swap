# Put an app screen onto the green phone screen of a still photo. The green area is found by colour, its four
# corners give the perspective, and the green mask itself is the cut-out, so a finger over the screen stays in
# front and the rounded corners stay round. Usage:
#   .venv/bin/python composite.py GREEN_PHOTO SCREEN_IMAGE OUT [--look none|filmed] [--debug]
# The phone must show its screen to the camera; the top of the screen is the short side nearer the top of the photo.
import argparse, sys
import cv2
import numpy as np

def green_mask(img, strict=True):
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    b, g, r = [img[:, :, i].astype(int) for i in range(3)]
    # Strong key green: hue in the green band and green clearly above red and blue.
    m = (cv2.inRange(hsv, (35, 80, 60), (90, 255, 255)) > 0) & (g - np.maximum(r, b) > 40)
    m = m.astype(np.uint8) * 255
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    n, lab, stats, _ = cv2.connectedComponentsWithStats(m)
    if n < 2:
        sys.exit("no green screen found")
    keep = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    m = np.where(lab == keep, 255, 0).astype(np.uint8)
    # Fill holes fully inside the green (tracking crosses on stock green screens). A finger always comes in from the
    # edge of the screen, so it is never a closed hole and stays in front.
    cnts, hier = cv2.findContours(m, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    if hier is not None:
        area = stats[keep, cv2.CC_STAT_AREA]
        for c, h in zip(cnts, hier[0]):
            # Small only: the phone's notch is a bigger hole and must stay.
            if h[3] >= 0 and cv2.contourArea(c) < 0.003 * area:
                cv2.drawContours(m, [c], -1, 255, -1)
    # A screen cut by the edge of the photo has no true corners: such photos do not go in the library.
    if strict and (m[:2].any() or m[-2:].any() or m[:, :2].any() or m[:, -2:].any()):
        sys.exit("the green screen touches the edge of the photo; use a photo with the whole screen inside")
    return m

def corners(mask):
    # The quad comes from the convex hull, so a finger cutting into the screen does not move the corners.
    cnt = max(cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0], key=cv2.contourArea)
    hull = cv2.convexHull(cnt)
    peri = cv2.arcLength(hull, True)
    quad = None
    for eps in np.linspace(0.01, 0.08, 30):
        a = cv2.approxPolyDP(hull, eps * peri, True)
        if len(a) == 4:
            quad = a.reshape(4, 2).astype(np.float32)
            break
    if quad is None:
        quad = cv2.boxPoints(cv2.minAreaRect(hull)).astype(np.float32)
    # Order: walk the quad, find the two short sides, the one with the smaller mean y is the top.
    c = quad.mean(0)
    quad = quad[np.argsort(np.arctan2(quad[:, 1] - c[1], quad[:, 0] - c[0]))]  # clockwise in image space
    sides = [np.linalg.norm(quad[i] - quad[(i + 1) % 4]) for i in range(4)]
    short = [i for i in range(4) if sides[i] <= sides[(i + 1) % 4]]
    tops = sorted(short, key=lambda i: (quad[i][1] + quad[(i + 1) % 4][1]))
    i = tops[0]
    tl, tr = quad[i], quad[(i + 1) % 4]
    br, bl = quad[(i + 2) % 4], quad[(i + 3) % 4]
    return np.array([tl, tr, br, bl], np.float32)

def filmed_look(screen):
    # A filmed screen: a touch brighter and softer, lifted blacks, slight bloom.
    s = screen.astype(np.float32) / 255
    s = 0.06 + 0.94 * s ** 0.9
    bloom = cv2.GaussianBlur(s, (0, 0), 12)
    s = 1 - (1 - s) * (1 - 0.18 * bloom)
    return np.clip(s * 255, 0, 255).astype(np.uint8)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("photo"); ap.add_argument("screen"); ap.add_argument("out")
    ap.add_argument("--look", default="filmed", choices=["none", "filmed"])
    ap.add_argument("--turn", type=int, default=0, help="quarter turns to fix the screen's direction when the guess is wrong")
    ap.add_argument("--debug", action="store_true")
    a = ap.parse_args()
    img = cv2.imread(a.photo)
    scr = cv2.imread(a.screen)
    mask = green_mask(img)
    q = np.roll(corners(mask), -a.turn, axis=0)
    if a.look == "filmed":
        scr = filmed_look(scr)
    h, w = scr.shape[:2]
    H = cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, h], [0, h]]), q)
    warped = cv2.warpPerspective(scr, H, (img.shape[1], img.shape[0]), flags=cv2.INTER_AREA)
    # Match the photo's softness: the photo is never as sharp as a raw screenshot.
    warped = cv2.GaussianBlur(warped, (0, 0), 0.6)
    # Alpha: the green mask grown by a pixel and feathered, so no green rim is left.
    alpha = cv2.GaussianBlur(cv2.dilate(mask, np.ones((3, 3), np.uint8)), (0, 0), 1.0).astype(np.float32)[..., None] / 255
    out = (warped * alpha + img * (1 - alpha)).astype(np.uint8)
    # Despill: green light left on edges and fingers next to the screen.
    band = cv2.dilate(mask, np.ones((25, 25), np.uint8)) > 0
    b, g, r = cv2.split(out)
    lim = np.maximum(r, b)
    g = np.where(band & (g > lim), ((g.astype(int) + lim) // 2).astype(np.uint8), g)
    out = cv2.merge([b, g, r])
    # Same grain as the photo.
    noise = np.random.default_rng(1).normal(0, 2.0, out.shape)
    out = np.clip(out + noise * alpha, 0, 255).astype(np.uint8)
    cv2.imwrite(a.out, out, [cv2.IMWRITE_JPEG_QUALITY, 94])
    if a.debug:
        d = img.copy()
        cv2.polylines(d, [q.astype(np.int32)], True, (0, 0, 255), 3)
        cv2.circle(d, tuple(q[0].astype(int)), 12, (255, 0, 0), -1)  # top-left in blue
        cv2.imwrite(a.out.replace(".jpg", "-debug.jpg"), d)
    print(a.out, "corners", q.round().astype(int).tolist())

if __name__ == "__main__":
    main()
