"""Draw the Christmas theme's light bulbs: old-fashioned C9 glass bulbs (a fat cone with a rounded nose) in a
green plastic socket, lit and unlit, in six colours, pointing eight ways. Each UI size gets one sprite sheet,
assets/lights/bulbs@<scale>.png: rows = colour x (lit, unlit), columns = angle (0 = pointing up, then every
45 degrees clockwise). The app cuts single bulbs out of the sheet, so it doesn't need Pillow.
Run: py tools/make_xmas_bulbs.py  (needs Pillow and numpy)."""
import json
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "assets", "lights")
COLOURS = {"red": (235, 30, 38), "gold": (255, 186, 32), "green": (28, 196, 72), "blue": (40, 120, 255),
           "orange": (255, 110, 20), "pink": (255, 70, 170)}
ANGLES = [0, 45, 90, 135, 180, 225, 270, 315]
SCALES = (100, 125, 150, 175, 200, 250, 300)
BASE = 34            # cell size in px at 100%: the bulb, its socket and its glow
S = 8                # drawn this many times bigger, then scaled down (smooth edges)


def bulb(col, lit):
    """One bulb pointing up, in a cell BASE*S square: glow, glass, highlights, socket."""
    n = BASE * S
    cx = n / 2
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    col = np.array(col, float)
    # glass: a C9 shape, widest near the base, tapering to a rounded nose
    top, bot = n * 0.20, n * 0.62
    hgt = bot - top
    yy, xx = np.mgrid[0:n, 0:n].astype(float)
    t = np.clip((yy - top) / hgt, 0, 1)                 # 0 at the nose, 1 at the base of the glass
    # a C9 profile: a rounded nose, the glass swelling to its widest about two thirds down, then pinching
    # in to the neck that sits in the socket
    half = n * 0.165 * (np.clip(t, 0, 1) ** 0.45 * 0.9 + 0.1) * (1 - 0.42 * np.clip((t - 0.72) / 0.28, 0, 1) ** 1.6)
    inside = (np.abs(xx - cx) <= half) & (yy >= top) & (yy <= bot)
    # round the nose a little more
    nose = ((xx - cx) ** 2 / (n * 0.07) ** 2 + (yy - (top + n * 0.06)) ** 2 / (n * 0.07) ** 2) <= 1
    inside |= nose
    u = np.where(half > 0, (xx - cx) / np.maximum(half, 1), 0)          # -1 left edge .. +1 right edge
    shade = 1 - 0.55 * np.clip(u, -1, 1) ** 2                           # rounder: darker at the sides
    shade *= 0.85 + 0.25 * (1 - t)                                      # the nose glows brightest
    if lit:
        glass = col * (0.55 + 0.6 * shade[..., None]) + 255 * 0.28 * (shade[..., None] ** 6)
    else:
        glass = col * (0.18 + 0.28 * shade[..., None])
    rgb = np.clip(glass, 0, 255)
    a = inside.astype(float)
    arr = np.zeros((n, n, 4))
    arr[..., :3] = rgb
    arr[..., 3] = a * (0.96 if lit else 0.98) * 255
    glass_img = Image.fromarray(arr.astype(np.uint8), "RGBA")
    # the glow behind the glass (lit only)
    if lit:
        g = np.exp(-(((xx - cx) / (n * 0.24)) ** 2 + ((yy - (top + hgt * 0.5)) / (n * 0.27)) ** 2))
        g *= np.clip(1 - np.hypot(xx - cx, yy - cx) / (n * 0.48), 0, 1)       # never reaches the cell edge
        glow = np.zeros((n, n, 4))
        glow[..., :3] = np.clip(col * 1.05 + 30, 0, 255)
        glow[..., 3] = np.clip(g * 200, 0, 255)
        img = Image.alpha_composite(img, Image.fromarray(glow.astype(np.uint8), "RGBA"))
    img = Image.alpha_composite(img, glass_img)
    d = ImageDraw.Draw(img)
    # highlights: a long soft streak down the left of the glass and a small hot spot near the nose
    hl = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    hd = ImageDraw.Draw(hl)
    hd.ellipse([cx - n * 0.085, top + hgt * 0.25, cx - n * 0.04, top + hgt * 0.80],
               fill=(255, 255, 255, 120 if lit else 70))
    hd.ellipse([cx - n * 0.035, top + n * 0.02, cx + n * 0.005, top + n * 0.06], fill=(255, 255, 255, 200 if lit else 90))
    hl = hl.filter(ImageFilter.GaussianBlur(n * 0.012))
    hl.putalpha(Image.fromarray(np.minimum(np.asarray(hl.split()[3]), (a * 255).astype(np.uint8))))
    img = Image.alpha_composite(img, hl)
    d = ImageDraw.Draw(img)
    # socket: green plastic, ridged, slightly wider than the neck of the glass
    sx0, sx1, sy0, sy1 = cx - n * 0.085, cx + n * 0.085, bot - n * 0.015, bot + n * 0.15
    d.rounded_rectangle([sx0, sy0, sx1, sy1], radius=n * 0.03, fill=(18, 70, 32, 255))
    for i in range(4):                                                  # ridges
        y = sy0 + (sy1 - sy0) * (0.18 + i * 0.22)
        d.line([sx0 + n * 0.01, y, sx1 - n * 0.01, y], fill=(10, 42, 20, 255), width=max(1, int(n * 0.012)))
    d.rectangle([sx0 + n * 0.015, sy0 + n * 0.01, sx0 + n * 0.04, sy1 - n * 0.02], fill=(70, 140, 80, 120))
    return img


def main():
    os.makedirs(OUT, exist_ok=True)
    big = {}
    for name, col in COLOURS.items():
        for lit in (True, False):
            b = bulb(col, lit)
            big[(name, lit)] = [b.rotate(-ang, resample=Image.BICUBIC, center=(b.width / 2, b.height / 2))
                                for ang in ANGLES]
    for sc in SCALES:
        cell = round(BASE * sc / 100)
        sheet = Image.new("RGBA", (cell * len(ANGLES), cell * len(COLOURS) * 2), (0, 0, 0, 0))
        r = 0
        for name in COLOURS:
            for lit in (True, False):
                for c, im in enumerate(big[(name, lit)]):
                    sheet.alpha_composite(im.resize((cell, cell), Image.LANCZOS), (c * cell, r * cell))
                r += 1
        sheet.save(os.path.join(OUT, f"bulbs@{sc}.png"))
    with open(os.path.join(OUT, "bulbs.json"), "w") as f:
        json.dump({"colours": list(COLOURS), "angles": ANGLES, "base": BASE,
                   "rows": "colour x (lit, unlit)"}, f, indent=1)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
