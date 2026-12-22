"""The Christmas theme's loose light bulbs (the strings across each page and over the snowy banner), cut
from the same photo-real frame picture as the Christmas frame, so they match it: six bulbs with their
snow-capped sockets, lit and unlit, hanging three ways. Writes assets/lights/bulbs@<scale>.png in the same
layout tools/make_xmas_bulbs.py used (rows = colour x (lit, unlit), columns = angle, 0 = pointing up, then
every 45 degrees clockwise), so the app reads them the same way and needs no Pillow.
Run: py tools/make_xmas_photo_bulbs.py   (needs numpy and opencv-python)."""
import json
import os

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "art", "christmas_frame_src.png")
OUT = os.path.join(os.path.dirname(HERE), "assets", "lights")
ANGLES = [135, 180, 225]       # strings hang their bulbs down, a little left or right (nearest one is used)
SCALES = (100, 125, 150, 175, 200, 250, 300)
BASE = 46                      # cell size at 100% (the bulb is 0.57 of it)
# (name, socket outline incl. its snow cap (4 corners, top-left first), box round the glass, hue shift)
# measured off the picture: bulbs hanging from the top rail
PICKS = [("red", [(1146, 64), (1169, 64), (1166, 101), (1150, 101)], (1148, 97, 1186, 147), 0),
         ("gold", [(466, 64), (492, 64), (488, 101), (469, 101)], (460, 98, 495, 148), 0),
         ("green", [(176, 65), (202, 65), (197, 103), (178, 103)], (170, 98, 203, 148), 0),
         ("blue", [(367, 64), (389, 66), (381, 106), (364, 105)], (348, 97, 386, 147), 0, 0.14),
         ("orange", [(569, 57), (593, 57), (589, 96), (572, 96)], (570, 92, 606, 138), 0),
         ("pink", [(1146, 64), (1169, 64), (1166, 101), (1150, 101)], (1148, 97, 1186, 147), 330)]
WORK = 240                     # cells are built this big, then scaled down


def bulb_shape(src, quad, box, lo=None):
    """Mask of the whole bulb (its glass, found by colour, plus the socket outline) and of the glass alone,
    in a crop round it; returns (crop, mask, glass, angle it leans by: 0 = hanging straight down)."""
    xs = [p[0] for p in quad] + [box[0], box[2]]
    ys = [p[1] for p in quad] + [box[1], box[3]]
    X0, Y0, X1, Y1 = min(xs) - 12, min(ys) - 12, max(xs) + 12, max(ys) + 12
    c = src[Y0:Y1, X0:X1].copy()
    hsv = cv2.cvtColor(c, cv2.COLOR_BGR2HSV)
    h, s, v = (hsv[..., i].astype(int) for i in range(3))
    inbox = np.zeros(v.shape, np.uint8)
    inbox[box[1] - Y0:box[3] - Y0, box[0] - X0:box[2] - X0] = 1
    vmax = v[inbox > 0].max()
    cool = np.median(h[inbox > 0]) >= 35                      # green and blue glass is darker round its core
    lo = lo or (0.30 if cool else 0.42)
    g = ((s > 60) & (v > lo * vmax)).astype(np.uint8)         # the glass, not the glow it throws
    g = cv2.morphologyEx(g * inbox, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(g, 8)
    g = (lab == 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))).astype(np.uint8)
    glass = np.zeros_like(g)
    pts = cv2.findNonZero(g).reshape(-1, 1, 2)
    cv2.fillConvexPoly(glass, cv2.convexHull(pts), 1)
    if cool:                                   # trim to the bulb's oval (its glow fills the box otherwise)
        (ex, ey), (ew, eh), ea = cv2.fitEllipse(pts)
        oval = np.zeros_like(g)
        cv2.ellipse(oval, ((ex, ey), (ew * 0.95, eh * 1.0), ea), 1, -1)
        glass &= oval
    sock = np.zeros_like(g)
    cv2.fillConvexPoly(sock, np.array([(x - X0, y - Y0) for x, y in quad], np.int32), 1)
    mask = np.maximum(glass, sock)
    top = np.array([(quad[0][0] + quad[1][0]) / 2 - X0, (quad[0][1] + quad[1][1]) / 2 - Y0])
    gy, gx = np.nonzero(glass)
    tip = np.array([gx.mean(), gy.max()])
    d = tip - top
    lean = np.degrees(np.arctan2(d[0], d[1]))          # >0: the nose swings right
    return c, mask, glass, lean


def upright(c, mask, glass, lean):
    """Turn the bulb so it points straight up (socket at the bottom)."""
    p = 30
    big = cv2.copyMakeBorder(c, p, p, p, p, cv2.BORDER_REPLICATE)
    mk = cv2.copyMakeBorder(mask * 255, p, p, p, p, cv2.BORDER_CONSTANT, value=0)
    gl = cv2.copyMakeBorder(glass * 255, p, p, p, p, cv2.BORDER_CONSTANT, value=0)
    ctr = (big.shape[1] / 2, big.shape[0] / 2)
    R = cv2.getRotationMatrix2D(ctr, 180 - lean, 1.0)
    rot = lambda a: cv2.warpAffine(a, R, (a.shape[1], a.shape[0]), flags=cv2.INTER_CUBIC)  # noqa: E731
    return rot(big), rot(mk), rot(gl)


def cell(c, mask, glass, lit, hue):
    """One bulb pointing up in a WORK x WORK cell (BGRA): socket end 0.27 of a cell below the centre,
    the nose 0.20 of a cell from the top, as the app expects."""
    ys, xs = np.nonzero(mask > 127)
    y0, y1, x0, x1 = ys.min(), ys.max(), xs.min(), xs.max()
    length = y1 - y0
    k = WORK * 0.57 / length
    cx = (x0 + x1) / 2
    M = np.float32([[k, 0, WORK / 2 - cx * k], [0, k, WORK * 0.77 - y1 * k]])
    warp = lambda a, f=cv2.INTER_AREA: cv2.warpAffine(a, M, (WORK, WORK), flags=f)  # noqa: E731
    col = warp(c).astype(np.float32)
    a = warp(mask, cv2.INTER_LINEAR).astype(np.float32) / 255
    g = warp(glass, cv2.INTER_LINEAR).astype(np.float32) / 255
    a = cv2.GaussianBlur(a, (0, 0), 0.8)
    if hue:
        hsv = cv2.cvtColor(np.clip(col, 0, 255).astype(np.uint8), cv2.COLOR_BGR2HSV)
        sel = g > 0.3
        hsv[..., 0] = np.where(sel, (hsv[..., 0].astype(int) + hue // 2) % 180, hsv[..., 0])
        col = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR).astype(np.float32)
    gk = cv2.GaussianBlur(g, (0, 0), 1.0)[..., None]
    if not lit:
        off = col * np.array([0.26, 0.24, 0.22], np.float32) + 8
        col = col * (1 - gk) + off * gk
        out = np.dstack([col, a * 255])
    else:
        # a soft glow of the glass's own colour round it
        gm = g > 0.5
        tint = col[gm].mean(0) if gm.any() else np.array([200, 200, 200], np.float32)
        tint = np.clip(tint * 1.25 + 25, 0, 255)
        glow = cv2.GaussianBlur(g, (0, 0), WORK * 0.07) * 1.1
        ga = np.clip(glow, 0, 0.6)
        A = a + ga * (1 - a)
        rgb = (col * a[..., None] + tint * (ga * (1 - a))[..., None]) / np.maximum(A, 1e-3)[..., None]
        out = np.dstack([rgb, A * 255])
    yy, xx = np.mgrid[0:WORK, 0:WORK]
    edge = np.clip((WORK * 0.5 - np.hypot(xx - WORK / 2, yy - WORK / 2)) / (WORK * 0.04), 0, 1)
    out[..., 3] *= edge                          # nothing reaches the cell's edge (no clipped glow)
    return out


def main():
    src = cv2.imread(SRC, cv2.IMREAD_COLOR)
    rows = []
    for name, quad, box, hue, *lo in PICKS:
        c, m, g, lean = bulb_shape(src, quad, box, *lo)
        cr, mr, gr = upright(c, m, g, lean)
        for lit in (True, False):
            base = cell(cr, mr, gr, lit, hue)
            row = []
            for ang in ANGLES:
                R = cv2.getRotationMatrix2D((WORK / 2, WORK / 2), -ang, 1.0)
                row.append(cv2.warpAffine(base, R, (WORK, WORK), flags=cv2.INTER_CUBIC))
            rows.append(np.concatenate(row, 1))
    sheet = np.clip(np.concatenate(rows, 0), 0, 255)
    os.makedirs(OUT, exist_ok=True)
    for pct in SCALES:
        n = int(round(BASE * pct / 100))
        small = cv2.resize(sheet, (n * len(ANGLES), n * len(PICKS) * 2), interpolation=cv2.INTER_AREA)
        out = np.clip(small, 0, 255).astype(np.uint8)
        key = (out[..., 0] == 1) & (out[..., 1] == 2) & (out[..., 2] == 3)   # #030201 is see-through on Windows
        out[key, :3] = (2, 3, 4)
        cv2.imwrite(os.path.join(OUT, f"bulbs@{pct}.png"), out)
    with open(os.path.join(OUT, "bulbs.json"), "w", encoding="utf-8") as f:
        json.dump({"colours": [p[0] for p in PICKS], "angles": ANGLES, "base": BASE,
                   "rows": "colour x (lit, unlit)", "from": "tools/art/christmas_frame_src.png"}, f, indent=1)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
