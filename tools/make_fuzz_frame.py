"""Make the Fuzz frames (assets/frames/fuzz, synthwave, toxic, obsidian, oilslick) from the PoE2 frame.

The metal is recoloured to Steam-friends-list gunmetal and navy, with a cold teal sheen on the
highlights, and the two skulls are rebuilt out of tiny green digits (like falling code frozen in the
shape of the skull). Run it again after the PoE2 frame art changes:

    py tools/make_fuzz_frame.py
Needs numpy and Pillow (only to make the art, not to run the tool).
"""
import json
import os
import random
import shutil

import numpy as np
from PIL import Image, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "assets", "frames", "poe2")
DST = os.path.join(ROOT, "assets", "frames", "fuzz")
# brightness -> colour: black, navy, Steam's #263a43 header, gunmetal #434953, pale steel, a teal-white glint
RAMP = [(0, (0, 0, 0)), (0.16, (12, 18, 26)), (0.34, (27, 40, 48)), (0.55, (58, 68, 80)),
        (0.78, (124, 146, 158)), (1, (196, 236, 226))]
CODE = (59, 233, 177)        # the avatar's code green (#3be9b1)
LIME = (213, 244, 177)       # Steam's friend-name pale lime (#d5f4b1)
KEY = (3, 2, 1)              # the transparent key colour the app uses on Windows: never paint it
DIGITS = "0123456789ACEF"


MODE = "steel"     # "steel" (gunmetal), "obsidian" (gloss black) or "oilslick" (rainbow black glass)
SKULL_CODE = True  # draw code digits on the skulls


def tint(a):
    if MODE == "obsidian":
        return obsidian(a)
    if MODE == "pine":
        return pine(a)
    if MODE == "oilslick":
        return oilslick(a)
    return steel(a)


def oilslick(a):
    """Black volcanic glass with an oil-slick sheen: blue in the shadows, purple on the mid-tones, pink where
    the light catches, and hard white glints on the raised edges."""
    lum = (0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]) / 255
    lum = np.clip(lum * 1.25, 0, 1)
    body = lum ** 1.7 * 0.42
    spec = np.clip((lum - 0.5) / 0.5, 0, 1) ** 1.8
    # the colour follows the metal's own shading, not the position in the picture: the frame is built from
    # separate pieces (corners, tiled edges), and a position-based sheen jumped from blue to pink at the joins
    # ... and the way each surface faces: slopes facing up-left turn blue, down-right pink, like light on an
    # oil film. Both come from the art itself, so the pieces still match where they meet.
    soft = np.asarray(Image.fromarray((lum * 255).astype(np.uint8), "L")
                      .filter(ImageFilter.GaussianBlur(max(1.5, a.shape[1] / 120)))).astype(float) / 255
    pad = np.pad(soft, 2, mode="edge")                           # thin strips (1 px edges) need a margin
    gy, gx = (g[2:-2, 2:-2] for g in np.gradient(pad))
    mag = np.hypot(gx, gy)
    facing = (gx + gy) / (mag + 1e-4) * np.clip(mag * 40, 0, 1)        # -1 up-left .. +1 down-right
    t = np.clip(0.5 + 0.5 * facing * 0.9 + (lum - 0.4) * 0.5, 0, 1)
    blue, purple, pink = np.array([0.25, 0.42, 1.0]), np.array([0.58, 0.30, 1.0]), np.array([1.0, 0.30, 0.78])
    col = np.where((t < 0.5)[..., None], blue + (purple - blue) * (t / 0.5)[..., None],
                   purple + (pink - purple) * ((t - 0.5) / 0.5)[..., None])
    sheen = (np.clip(lum - 0.12, 0, 0.5) / 0.5) ** 1.3 * 0.7
    rgb = (body[..., None] * np.array([0.5, 0.45, 0.65]) + sheen[..., None] * col
           + spec[..., None] * np.array([0.97, 0.95, 1.0]))
    return np.clip(rgb, 0, 1) * 255


def obsidian(a):
    """Polished black, like a gloss-black weapon camo: the metal turns to near-black lacquer, raised edges catch
    hard white highlights, and a soft cool reflection runs along the top of each curve. No colour, just
    black and light."""
    raw = (0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2])
    # smooth the metal's grain away first: lacquer is glossy, not gritty
    lum = np.asarray(Image.fromarray(np.clip(raw, 0, 255).astype(np.uint8), "L")
                     .filter(ImageFilter.GaussianBlur(max(0.8, a.shape[1] / 260)))).astype(float) / 255
    lum = np.clip(lum * 1.65, 0, 1)
    body = lum ** 1.6 * 0.20                                  # deep lacquer black, the shape still readable
    # a soft reflection on the curved surfaces facing the light ...
    refl = np.clip((lum - 0.22) / 0.45, 0, 1) ** 1.7 * 0.5
    # ... and sharp specular glints on the brightest edges
    spec = np.clip((lum - 0.66) / 0.34, 0, 1) ** 1.4 * 0.95
    v = body + refl + spec
    rgb = v[..., None] * np.array([0.92, 0.95, 1.0])          # the faintest cool cast, like a studio light
    return np.clip(rgb, 0, 1) * 255


def pine(a):
    """Christmas: deep evergreen lacquer with gilded edges, like a glossy green bauble with gold trim. The
    shadows are pine green, the curves catch a lighter green, and the raised edges shine gold."""
    raw = (0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2])
    lum = np.asarray(Image.fromarray(np.clip(raw, 0, 255).astype(np.uint8), "L")
                     .filter(ImageFilter.GaussianBlur(max(0.8, a.shape[1] / 260)))).astype(float) / 255
    lum = np.clip(lum * 1.65, 0, 1)
    body = (lum ** 1.3 * 0.34)[..., None] * np.array([0.12, 0.34, 0.20])        # pine green
    refl = (np.clip((lum - 0.25) / 0.45, 0, 1) ** 1.8 * 0.30)[..., None] * np.array([0.32, 0.55, 0.36])
    spec = (np.clip((lum - 0.55) / 0.45, 0, 1) ** 1.2 * 1.05)[..., None] * np.array([1.0, 0.80, 0.40])  # gold
    return np.clip(body + refl + spec, 0, 1) * 255


def steel(a):
    xs = np.array([p for p, _ in RAMP])
    cs = np.array([c for _, c in RAMP], float)
    lum = (0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]) / 255
    lum = np.clip(lum * 1.2, 0, 1)
    return np.stack([np.interp(lum, xs, cs[:, i]) for i in range(3)], -1)


# A 3×5 pixel font: tiny digits stay crisp (a normal font at 5 px is a blur)
GLYPHS = {
    "0": ["111", "101", "101", "101", "111"], "1": ["010", "110", "010", "010", "111"],
    "2": ["111", "001", "111", "100", "111"], "3": ["111", "001", "011", "001", "111"],
    "4": ["101", "101", "111", "001", "001"], "5": ["111", "100", "111", "001", "111"],
    "6": ["111", "100", "111", "101", "111"], "7": ["111", "001", "010", "010", "010"],
    "8": ["111", "101", "111", "101", "111"], "9": ["111", "101", "111", "001", "111"],
    "A": ["010", "101", "111", "101", "101"], "C": ["011", "100", "100", "100", "011"],
    "E": ["111", "100", "110", "100", "111"], "F": ["111", "100", "110", "100", "100"],
    "D": ["110", "101", "101", "101", "110"], "L": ["100", "100", "100", "100", "111"],
    "N": ["110", "101", "101", "101", "101"],
}


# Hidden in the code (fractions of the crest's width and height, so every UI size puts them in the same place).
# They're coloured like the code around them, so they read as random code at a glance:
#   1984  the bottom row of the top skull (Mike's pick)
#   2600  the hacker quarterly, and Mike's old GitHub handle      101   Neo's room, and MrAnderson-101
#   0451  the classic immersive-sim door code                     1337  leet
#   E0L   End of Line (Tron), and EndOfLineLabs                   N30   Neo
#   1999  The Matrix's year                                        C0DE  code
MESSAGES = {
    "crest_top": [("1984", 0.5, 0.53, True), ("2600", 0.50, 0.07, False), ("101", 0.50, 0.33, False),
                  ("0451", 0.17, 0.33, False), ("1337", 0.84, 0.33, False), ("C0DE", 0.50, 0.40, False)],
    "crest_bottom": [("E0L", 0.50, 0.38, True), ("N30", 0.50, 0.17, False), ("1999", 0.22, 0.38, False),
                     ("C0DE", 0.78, 0.38, False), ("101", 0.50, 0.63, False)],
}


def code_skull(rgba, scale_pct, name="crest_top"):
    """The skull with crisp green code running down it in columns, like falling code frozen in its shape, with
    a few easter eggs hidden in it (MESSAGES). Only the skull and its horns get code, not the plate under it."""
    a = rgba.astype(float)
    h, w = a.shape[:2]
    alpha = a[..., 3] / 255
    lum = (0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2]) / 255
    out = np.concatenate([tint(a), a[..., 3:]], -1)
    k = max(1, round(scale_pct / 100))                       # pixel size of one font pixel
    gw, gh = 3 * k, 5 * k
    cw, ch = gw + k, gh + k                                  # cell incl. gaps
    rng = random.Random(scale_pct)

    def fits(x, y):
        return 0 <= x and x + gw <= w and 0 <= y and y + gh <= h and alpha[y:y + gh, x:x + gw].min() >= 0.95

    def bright(x, y):
        v = float(lum[y:y + gh, x:x + gw].mean())
        return min(1.0, max(0.0, (v - 0.08) * 2.0))

    cells = {}                                               # (column, row) -> (char, strength, colour)
    for ci, x in enumerate(range(0, w - gw, cw)):
        if rng.random() < 0.12:                              # some columns stay dark, like gaps in the rain
            continue
        run = rng.randint(5, 12)                             # each column: a few glyphs fading downwards
        start = rng.randint(0, max(0, h // ch))
        for ri, y in enumerate(range(0, h - gh, ch)):
            fx, fy = x / w, y / h
            if fy > 0.62 or (fy > 0.42 and not 0.38 < fx < 0.62):
                continue                                     # keep the plate under the skull clean
            if not fits(x, y):                               # whole glyph on the metal: none cut off
                continue
            v = bright(x, y)
            pos = (ri - start) % (run + 2)
            if pos >= run or v < 0.1:
                continue
            fade = 1 - pos / (run + 1)
            hot = pos == 0
            strength = (0.55 + 0.45 * v) * (0.45 + 0.55 * fade) * (1.0 if hot else 0.9)
            cells[(ci, ri)] = (rng.choice(DIGITS), strength, LIME if hot else CODE)
    # the easter eggs: only the characters change. Brightness and colour stay as random as the code around
    # them, so they hide in plain sight unless you read the code.
    egg = random.Random(1999 + scale_pct)
    for text, fx, fy, _hot in MESSAGES.get(name, []):
        ri = round(fy * h / ch)
        c0 = round(fx * w / cw - len(text) / 2)
        for j_, chr_ in enumerate(text):
            x, y = (c0 + j_) * cw, ri * ch
            if not (0 <= x and x + gw <= w and y + gh <= h and alpha[y:y + gh, x:x + gw].mean() >= 0.5):
                continue
            if (c0 + j_, ri) in cells:
                _c, strength, colour = cells[(c0 + j_, ri)]
            else:
                strength = (0.55 + 0.45 * bright(x, y)) * egg.uniform(0.5, 0.95)
                colour = LIME if egg.random() < 0.15 else CODE
            cells[(c0 + j_, ri)] = (chr_, strength, colour)
    for (ci, ri), (chr_, strength, colour) in cells.items():
        x, y = ci * cw, ri * ch
        col = np.array(colour, float)
        for gy, row in enumerate(GLYPHS[chr_]):
            for gx, bit in enumerate(row):
                if bit == "1":
                    ys, xs_ = slice(y + gy * k, y + (gy + 1) * k), slice(x + gx * k, x + (gx + 1) * k)
                    out[ys, xs_, :3] = out[ys, xs_, :3] * (1 - strength) + col * strength
    out[..., 3] = rgba[..., 3]
    return out.round().astype(np.uint8)


# folder -> (code colour, hot digit colour, metal, code on the skulls?)
# (The Christmas frame is a photo-real picture now: tools/make_xmas_photo_frame.py.)
VARIANTS = {"fuzz": ((59, 233, 177), (213, 244, 177), "steel", True),          # Fuzz: code-green skulls
            "synthwave": (None, None, "obsidian", False),                      # Synthwave: hot pink skulls
            "toxic": (None, None, "obsidian", False),                          # Toxic: lime-to-pink skulls
            "obsidian": (None, None, "obsidian", False),                       # Obsidian: gloss black, plain
            "oilslick": (None, None, "oilslick", False)}                       # The Void: rainbow glass, plain


# Skulls lit in a colour the way the PoE2 frame lights its skull red: the colour sits where the original art
# is red (the dome) and melts into the metal around it, and the rest of the skull stays readable metal.
# (edge colour, centre colour): the centre of the glow takes the second colour.
SKULL_GLOW = {"synthwave": ((255, 79, 176), (255, 120, 200)),      # Synthwave: hot pink (#ff4fb0) throughout
              "toxic": ((255, 62, 165), (198, 255, 61)),           # Toxic: acid lime core, hot pink rim
              "christmas": ((190, 20, 36), (235, 52, 60))}         # Christmas: cranberry red
NAME = ""


def glow_skull(a, colours):
    """Recolour a PoE2 crest: its brown metal becomes dark gunmetal (black further out, matching the frame),
    and its red skull dome becomes `colours`, using the art's own red as the mask, softened, so the colour
    fades into the metal exactly where the original red fades into brown."""
    base = tint(a.astype(float))
    r, g, b = (a[..., i].astype(float) for i in range(3))
    red = np.clip((0.55 - g / (r + 1)) / 0.25, 0, 1) * np.clip((r - 25) / 60, 0, 1)
    h, w = a.shape[:2]
    sig = max(1.0, w / 130)
    blur = lambda x, k: np.asarray(Image.fromarray((np.clip(x, 0, 1) * 255).astype(np.uint8))  # noqa: E731
                                   .filter(ImageFilter.GaussianBlur(sig * k))).astype(float) / 255
    lum = np.clip((0.299 * r + 0.587 * g + 0.114 * b) / 255 * 1.7, 0, 1)
    # the skull itself (face, jaw) stays visible: grey metal there, fading to the frame's gloss black around
    zone = np.clip(blur(red, 13.0) * 7.0, 0, 1)
    metal = (lum ** 1.0 * 0.78)[..., None] * np.array([0.86, 0.86, 0.92]) * 255
    base = base * (1 - zone[..., None]) + np.maximum(base, metal) * zone[..., None]
    # the colour: strong on the dome, a soft bleed around it
    core = np.clip(blur(red, 1.2) * 1.4, 0, 1)
    bleed = blur(red, 4.5) * 0.85
    m = np.clip(core + bleed * (1 - core), 0, 1)
    edge, centre = np.array(colours[0], float) / 255, np.array(colours[1], float) / 255
    t = np.clip(blur(red, 6.0) * 3.2 - 0.25, 0, 1)                # 0 at the rim of the glow, 1 in its middle
    t = (t * t * (3 - 2 * t))[..., None]
    col = edge + (centre - edge) * t
    lit = np.clip(lum ** 1.05 * 1.3, 0, 1)[..., None] * col * 255
    lit += (np.clip((lum - 0.8) / 0.2, 0, 1) ** 1.5 * 70)[..., None]      # soft glints on the brightest bumps
    return np.clip(base * (1 - m[..., None]) + lit * m[..., None], 0, 255)


# Frames whose bottom corners come out brighter than the rest (Fuzz's pale steel catches the cobwebs): their
# brightness is matched to the top corners, so all four corners sit at the same level as the frame.
MATCH_BOTTOM = {"fuzz"}


def rail_free(o, f):
    """1 inside a bottom corner piece, 0 on the stretches of rail that run on into the bottom edge and the
    side edge (feathered), so the darkening never makes a step where a corner meets its edges."""
    h, w = o.shape[:2]
    sc = "@" + f.split("@")[1] if "@" in f else ".png"
    eb = Image.open(os.path.join(SRC, "edge_b" + sc)).size[1]                      # bottom rail height
    side = "edge_l" if f.startswith("frame_bl") else "edge_r"
    es = Image.open(os.path.join(SRC, side + sc)).size[0]                          # side rail width
    yy, xx = np.mgrid[0:h, 0:w].astype(float)
    feather = max(2.0, w / 60)
    from_side = xx if f.startswith("frame_bl") else (w - 1 - xx)
    m = np.clip((h - eb - yy) / feather, 0, 1) * np.clip((from_side - es) / feather, 0, 1)
    return m


def match_to(o, ref, mask=None):
    """Give `o` (RGBA) the brightness spread of `ref` (RGBA): the same shades, darkest to brightest, so the
    detail and the glints stay but the piece is no brighter overall than `ref`."""
    lum = lambda x: 0.299 * x[..., 0] + 0.587 * x[..., 1] + 0.114 * x[..., 2]  # noqa: E731
    m, mr = o[..., 3] > 0, ref[..., 3] > 0
    lo, lr = lum(o.astype(float)), lum(ref.astype(float))
    qs = np.linspace(0, 100, 101)
    src_q, ref_q = np.percentile(lo[m], qs), np.percentile(lr[mr], qs)
    new = np.interp(lo, src_q, ref_q)
    k = np.where(lo > 0.5, np.minimum(new / np.maximum(lo, 0.5), 1.0), 1.0)    # only ever darker
    if mask is not None:
        k = 1 - (1 - k) * mask
    out = o.astype(float)
    out[..., :3] *= k[..., None]
    return out.round().astype(np.uint8)


def main(only=None):
    global CODE, LIME, DST, MODE, SKULL_CODE, NAME
    for name, (code, hot, mode, skull_code) in VARIANTS.items():
        if only and name not in only:
            continue
        CODE, LIME, MODE, SKULL_CODE, NAME = code, hot, mode, skull_code, name
        DST = os.path.join(ROOT, "assets", "frames", name)
        make()


def make():
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    os.makedirs(DST)
    for f in sorted(os.listdir(SRC)):
        p = os.path.join(SRC, f)
        if not f.endswith(".png"):
            if f == "frame.json":
                meta = json.load(open(p, encoding="utf-8"))
                meta["source"] = "made by tools/make_fuzz_frame.py from the PoE2 frame"
                json.dump(meta, open(os.path.join(DST, f), "w", encoding="utf-8"), indent=1)
            elif os.path.isfile(p):
                shutil.copyfile(p, os.path.join(DST, f))
            continue
        a = np.array(Image.open(p).convert("RGBA"))
        if f.startswith("crest_") and SKULL_CODE:
            pct = int(f.split("@")[1].split(".")[0]) if "@" in f else 100
            o = code_skull(a, pct, f.split("@")[0].split(".")[0])
        elif f.startswith("crest_") and NAME in SKULL_GLOW:
            rgb = glow_skull(a, SKULL_GLOW[NAME])
            o = np.concatenate([rgb, a[..., 3:].astype(float)], -1).round().astype(np.uint8)
        else:
            o = np.concatenate([tint(a.astype(float)), a[..., 3:].astype(float)], -1).round().astype(np.uint8)
        if NAME in MATCH_BOTTOM and f.startswith(("frame_bl", "frame_br")):
            top = os.path.join(SRC, f.replace("frame_b", "frame_t"))
            ta = np.array(Image.open(top).convert("RGBA"))
            tref = np.concatenate([tint(ta.astype(float)), ta[..., 3:].astype(float)], -1).round().astype(np.uint8)
            o = match_to(o, tref, rail_free(o, f))
        key = (o[..., :3] == KEY).all(-1) & (o[..., 3] > 0)
        o[key, :3] = (4, 3, 2)
        Image.fromarray(o).save(os.path.join(DST, f))
    print("wrote", DST)


if __name__ == "__main__":
    import sys
    main(sys.argv[1:] or None)          # e.g. `py tools/make_fuzz_frame.py steel` makes just that one
