"""Turn the photo-real Christmas frame picture (tools/art/christmas_frame_src.png) into the Christmas
theme's frame pieces: four corners, two skull crests, and edge sections that repeat seamlessly so the frame
fits any window size. Also writes a sheet of every bulb in each colour and switched off (so the colours can be mixed up and the
bulbs can twinkle) and frame.json.

Needs numpy, opencv-python and Pillow (only for making the art; the app itself needs none of them).
Run:  py tools/make_xmas_photo_frame.py
"""
import json
import os
import sys

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "art", "christmas_frame_src.png")
OUT = os.path.join(HERE, "..", "assets", "frames", "christmas")
BG = (0x0f, 0x1f, 0x17)            # the Christmas theme's page colour (RGB)
NATIVE = 200                        # the picture is drawn at the size used for 200% display scaling
SIZES = [100, 125, 150, 175, 200, 250, 300]
PAD = 60

# measurements of the picture (pixels, original image)
OUTER = (10, 40, 1334, 692)        # outside edge of the gilt rails
INNER = (70, 100, 1268, 633)       # the opening
M = 44                              # room kept outside the rails (snow, cord, bulbs that hang out)
SIDES = {"l": 100, "t": 100, "r": 112, "b": 96}   # rail + the bulbs that hang inward
TITLE_BAND = 62                     # room for the window title inside the opening, under the bulbs
FEATHER = 20
SKULL_IRON = [(600, 690, 760, 742)]   # the bottom skull and its scrollwork, below the rail on a black sky


def matte(im):
    """Alpha for the frame, cord, bulbs and snow; the backdrop (sky, the dark opening, snowflakes) goes."""
    H, W = im.shape[:2]
    f = im.astype(np.float32)
    rail = np.zeros((H, W), np.float32)
    rail[OUTER[1]:OUTER[3], OUTER[0]:OUTER[2]] = 1
    rail[INNER[1]:INNER[3], INNER[0]:INNER[2]] = 0
    rail = cv2.GaussianBlur(rail, (0, 0), 1.0)
    small = cv2.resize(im, (W // 4, H // 4), interpolation=cv2.INTER_AREA)
    bg = cv2.medianBlur(small, 21)
    bg = cv2.GaussianBlur(cv2.resize(bg, (W, H), interpolation=cv2.INTER_CUBIC), (0, 0), 6).astype(np.float32)
    diff = np.abs(f - bg).max(2)
    a = np.clip((diff - 12) / 50, 0, 1)
    blobs = (a > 0.2).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(blobs, 8)
    small_ids = np.zeros(n, bool)
    small_ids[1:] = st[1:, cv2.CC_STAT_AREA] < 90          # snowflakes are small and on their own
    flakes = cv2.dilate(small_ids[lab].astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    a[flakes & (rail < 0.5)] = 0
    alpha = np.maximum(a, rail)
    au = np.maximum(alpha, 1e-3)[..., None]
    col = np.clip((f - bg * (1 - au)) / au, 0, 255)
    col = np.where(alpha[..., None] > 0.98, f, col)
    return col, alpha


def build():
    raw = cv2.imread(SRC, cv2.IMREAD_COLOR)
    if raw is None:
        sys.exit(f"Can't read {SRC}")
    rgb = cv2.cvtColor(raw, cv2.COLOR_BGR2RGB)
    col, alpha = matte(rgb)
    H, W = alpha.shape
    # inside the rails' outer edge: laid over the page colour, fully solid. Outside: cut out (no soft edge,
    # because Windows makes one exact colour see-through there).
    inside = np.zeros((H, W), bool)
    inside[OUTER[1]:OUTER[3], OUTER[0]:OUTER[2]] = True
    bgc = np.array(BG, np.float32)
    over = col * alpha[..., None] + bgc * (1 - alpha[..., None])
    # outside the rails the sky is almost black, so dark iron (the skulls' scrollwork, the cord) is found
    # by brightness too; then lone specks (falling snow) are dropped and small holes filled
    lum = rgb.astype(np.float32).mean(2)
    near_skull = np.zeros((H, W), bool)
    for x0, y0, x1, y1 in SKULL_IRON:
        near_skull[y0:y1, x0:x1] = True
    iron = near_skull & (cv2.GaussianBlur(lum, (0, 0), 2.0) > 12)
    out = ((alpha > 0.45) | iron).astype(np.uint8)
    out = cv2.morphologyEx(out, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(out, 8)
    big = np.zeros(n, bool)
    big[1:] = st[1:, cv2.CC_STAT_AREA] >= 150
    out = big[lab]
    ao = np.where(inside, 1.0, out.astype(np.float32))
    col = np.where((iron & (alpha < 0.45))[..., None], rgb.astype(np.float32), col)   # dark iron: as it is
    rgbo = np.where(inside[..., None], over, col)
    img = np.zeros((H + 2 * PAD, W + 2 * PAD, 4), np.float32)
    img[PAD:PAD + H, PAD:PAD + W, :3] = rgbo
    img[PAD:PAD + H, PAD:PAD + W, 3] = ao * 255
    dim = dimmed(img)
    return img, dim


def bulb_mask(img):
    rgb = np.clip(img[..., :3], 0, 255).astype(np.uint8)
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    m = ((hsv[..., 2] > 120) & (hsv[..., 1] > 70)).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(m, 8)
    keep = np.zeros(n, bool)
    keep[1:] = st[1:, cv2.CC_STAT_AREA] > 120
    return keep[lab].astype(np.uint8), [(st[i], i) for i in range(1, n) if keep[i]], lab


def dimmed(img):
    """The same picture with every bulb switched off: dark glass, and its glow on the rail gone."""
    m, _, _ = bulb_mask(img)
    glass = cv2.GaussianBlur(cv2.dilate(m, np.ones((5, 5), np.uint8)).astype(np.float32), (0, 0), 2)
    glow = cv2.GaussianBlur(m.astype(np.float32), (0, 0), 14) * 1.6
    d = img.copy()
    rgb = d[..., :3]
    off = rgb * np.array([0.22, 0.22, 0.24], np.float32) + 6      # unlit glass keeps a little of its colour
    k = np.clip(glass, 0, 1)[..., None]
    rgb = rgb * (1 - k) + off * k
    g = np.clip(glow, 0, 0.55)[..., None] * (1 - k)
    rgb = rgb * (1 - g) + rgb * 0.62 * g                           # the halo round it fades
    d[..., :3] = rgb
    return d


def P(x):                     # original picture -> padded
    return x + PAD


def crop(img, x0, y0, x1, y1):
    return img[P(y0):P(y1), P(x0):P(x1)].copy()


def seam_cost(a, b):
    return float(np.mean((a[..., :3] - b[..., :3]) ** 2))


def find_period(img, horizontal, start, lo, hi, rows, anchor):
    """Best repeat length for a section of rail starting (anchor 'start') or ending ('end') at `start`."""
    best = None
    for p in range(lo, hi + 1):
        if horizontal:
            if anchor == "start":
                a = img[P(rows[0]):P(rows[1]), P(start):P(start) + 4]
                b = img[P(rows[0]):P(rows[1]), P(start + p):P(start + p) + 4]
            else:
                a = img[P(rows[0]):P(rows[1]), P(start):P(start) + 4]
                b = img[P(rows[0]):P(rows[1]), P(start - p):P(start - p) + 4]
        else:
            if anchor == "start":
                a = img[P(start):P(start) + 4, P(rows[0]):P(rows[1])]
                b = img[P(start + p):P(start + p) + 4, P(rows[0]):P(rows[1])]
            else:
                a = img[P(start):P(start) + 4, P(rows[0]):P(rows[1])]
                b = img[P(start - p):P(start - p) + 4, P(rows[0]):P(rows[1])]
        c = seam_cost(a, b)
        if best is None or c < best[0]:
            best = (c, p)
    return best[1]


def make_tile(img, horizontal, start, p, rows, anchor, k=24):
    """Cut one repeat of rail and blend its far end into what followed it, so copies join without a seam."""
    r0, r1 = P(rows[0]), P(rows[1])
    if horizontal:
        s = img[r0:r1].transpose(1, 0, 2)                    # work along axis 0
    else:
        s = img[:, r0:r1]
    a = P(start)
    if anchor == "start":
        t = s[a:a + p].copy()
        w = np.linspace(0, 1, k, dtype=np.float32)[:, None, None]
        t[p - k:] = t[p - k:] * (1 - w) + s[a - k:a] * w
    else:
        t = s[a - p:a].copy()
        w = np.linspace(1, 0, k, dtype=np.float32)[:, None, None]
        t[:k] = t[:k] * (1 - w) + s[a:a + k] * w
    return t.transpose(1, 0, 2).copy() if horizontal else t


def feather(piece, sides, n=FEATHER):
    a = piece[..., 3]
    h, w = a.shape
    ramp = np.linspace(0, 1, n, dtype=np.float32)
    if "l" in sides:
        a[:, :n] *= ramp[None, :]
    if "r" in sides:
        a[:, w - n:] *= ramp[::-1][None, :]
    if "t" in sides:
        a[:n, :] *= ramp[:, None]
    return piece


def resize(arr, k, tile_axis=None):
    """Scale a piece; repeating sections are scaled three-up so their ends still meet cleanly."""
    h, w = arr.shape[:2]
    if tile_axis is not None:
        reps = (1, 3, 1) if tile_axis == 1 else (3, 1, 1)
        big = np.tile(arr, reps)
        nw, nh = max(1, round(w * k)), max(1, round(h * k))
        bw, bh = (nw * 3, nh) if tile_axis == 1 else (nw, nh * 3)
        out = cv2.resize(big, (bw, bh), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_LANCZOS4)
        return out[:, nw:2 * nw] if tile_axis == 1 else out[nh:2 * nh]
    nw, nh = max(1, round(w * k)), max(1, round(h * k))
    return cv2.resize(arr, (nw, nh), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_LANCZOS4)


def save(arr, path):
    a = np.clip(arr, 0, 255).astype(np.uint8)
    key = (a[..., 0] == 3) & (a[..., 1] == 2) & (a[..., 2] == 1)     # the app's see-through colour (#030201)
    a[key, :3] = (4, 3, 2)
    cv2.imwrite(path, cv2.cvtColor(a, cv2.COLOR_RGBA2BGRA))


COLOURS = {"red": 0, "orange": 11, "gold": 22, "green": 62, "blue": 108}   # OpenCV hues (0-180)


def bulbs_in(piece, k):
    """Where the lit bulbs are: [x, y, w, h] boxes with room round them for the glow, and each one's glass."""
    m, comps, lab = bulb_mask(piece)
    g = max(3, int(round(10 * k)))
    H, W = m.shape
    out = []
    for st, i in comps:
        x, y, w, h = (int(v) for v in st[:4])
        x0, y0, x1, y1 = max(0, x - g), max(0, y - g), min(W, x + w + g), min(H, y + h + g)
        out.append(((x0, y0, x1 - x0, y1 - y0), lab[y0:y1, x0:x1] == i, g))
    return out



def variants(lit, off, glass, g):
    """One bulb (and its glow) in each colour, plus switched off. Each fades out towards the box edge, so
    laid over the frame it only changes this bulb."""
    dist = cv2.distanceTransform((~glass).astype(np.uint8), cv2.DIST_L2, 3)
    fade = np.clip(1 - dist / g, 0, 1) ** 0.8
    rgb = np.clip(lit[..., :3], 0, 255).astype(np.uint8)
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
    h, sat = hsv[..., 0].astype(int), hsv[..., 1].astype(int)
    socket = (h >= 68) & (h <= 102) & (sat < 110)
    tint = (sat > 45) & ~socket                         # coloured glass and its coloured glow
    out = []
    for hue in COLOURS.values():
        v = hsv.copy()
        v[..., 0] = np.where(tint, hue, v[..., 0])
        if hue in (62, 108):                            # green and blue glass: a touch more colour
            v[..., 1] = np.where(tint, np.clip(sat * 1.1, 0, 255), v[..., 1]).astype(np.uint8)
        c = cv2.cvtColor(v, cv2.COLOR_HSV2RGB).astype(np.float32)
        out.append(np.dstack([c, lit[..., 3] * fade]))
    out.append(np.dstack([off[..., :3], off[..., 3] * fade]))
    return out


def main():
    img, dim = build()
    OL, OT, OR, OB = OUTER
    L, T, R, B = SIDES["l"], SIDES["t"], SIDES["r"], SIDES["b"]
    Xa, Ya, Xb, Yb = OL - M, OT - M, OR + M, OB + M
    # where the corner and crest pieces are cut (gaps between bulbs)
    TLx, TLy = 155, 205
    TRx, TRy = 1110, 205
    BLx, BLy = 230, 545
    BRx, BRy = 1090, 555
    CT = (555, 795)          # top crest; skull centre 675
    CB = (560, 800)          # bottom crest; skull centre 680
    CB_Y0, CB_Y1 = OB - B, 760
    pieces = {
        "frame_tl": ((Xa, Ya, TLx, TLy), ""),
        "frame_tr": ((TRx, Ya, Xb, TRy), ""),
        "frame_bl": ((Xa, BLy, BLx, Yb), "t"),
        "frame_br": ((BRx, BRy, Xb, Yb), "t"),
        "crest_top": ((CT[0], Ya, CT[1], OT + T), "lr"),
        "crest_bottom": ((CB[0], CB_Y0, CB[1], CB_Y1), "lr"),
    }
    # repeating sections of rail: (axis, anchor point, anchor, search range, cross-section)
    runs = {
        "edge_t": (True, TLx, "start", (120, CT[0] - TLx - 30), (Ya, OT + T)),
        "edge_t2": (True, TRx, "end", (120, TRx - CT[1] - 30), (Ya, OT + T)),
        "edge_b": (True, BLx, "start", (120, CB[0] - BLx - 30), (OB - B, Yb)),
        "edge_b2": (True, BRx, "end", (120, BRx - CB[1] - 30), (OB - B, Yb)),
        "edge_l": (False, TLy, "start", (220, BLy - TLy - 30), (Xa, OL + L)),
        "edge_r": (False, TRy, "start", (220, BRy - TRy - 30), (OR - R, Xb)),
    }
    os.makedirs(OUT, exist_ok=True)
    for f in os.listdir(OUT):
        if f.endswith(".png") or f == "frame.json":
            os.remove(os.path.join(OUT, f))
    native = {}
    for name, (box, fe) in pieces.items():
        x0, y0, x1, y1 = box
        native[name] = (feather(crop(img, *box), fe), feather(crop(dim, *box), fe), None)
    periods = {}
    for name, (horiz, start, anchor, (lo, hi), rows) in runs.items():
        p = find_period(img, horiz, start, lo, hi, rows, anchor)
        periods[name] = p
        native[name] = (make_tile(img, horiz, start, p, rows, anchor), make_tile(dim, horiz, start, p, rows, anchor),
                        1 if horiz else 0)
    print("repeat lengths:", periods)
    meta = {"photo": True, "tile": True, "sizes": {}, "bulbs": {}, "colours": list(COLOURS)}
    for pct in SIZES:
        k = pct / NATIVE
        sfx = "" if pct == 100 else f"@{pct}"
        bulbs, cells, sx = {}, [], 0
        for name, (lit, off, axis) in native.items():
            a, d = resize(lit, k, axis), resize(off, k, axis)
            save(a, os.path.join(OUT, f"{name}{sfx}.png"))
            bulbs[name] = []
            for (x, y, w, h), glass, g in bulbs_in(a, k):
                cells.append(variants(a[y:y + h, x:x + w], d[y:y + h, x:x + w], glass, g))
                bulbs[name].append([x, y, w, h, sx])          # sx: where its copies sit in the sheet
                sx += w
        rh = max(c[0].shape[0] for c in cells)
        rows = len(COLOURS) + 1
        sheet = np.zeros((rh * rows, sx, 4), np.float32)
        x = 0
        for c in cells:
            for r, v in enumerate(c):
                sheet[r * rh:r * rh + v.shape[0], x:x + v.shape[1]] = v
            x += c[0].shape[1]
        sheet[sheet[..., 3] < 2] = 0                       # empty corners: nothing to store
        save(sheet, os.path.join(OUT, f"bulbs_col{sfx}.png"))
        meta["bulb_row"] = meta.get("bulb_row", {})
        meta["bulb_row"][str(pct)] = rh
        meta["bulbs"][str(pct)] = bulbs
        s = lambda v: int(round(v * k))
        meta["sizes"][str(pct)] = {
            "margin": s(M), "side_l": s(L), "side_r": s(R), "side_t": s(T), "side_b": s(B),
            "corner": s(TLx - Xa), "title_band": s(TITLE_BAND),
            "crest_top": {"anchor_x": s(675 - CT[0]), "anchor_y": s(OT - Ya)},
            "crest_bottom": {"anchor_x": s(680 - CB[0]), "anchor_y": s(OB - CB_Y0), "dome": 0},
            "web_h": 0, "web_w": 0,
        }
    with open(os.path.join(OUT, "frame.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=1)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
