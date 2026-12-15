"""Stain the frame's skulls and corner filigree with a colour that fades smoothly into the rest.
PoE2: blood-red on the bronze frame. PoE1: silver on the steel-blue frame.

    py tools/stain_frame.py <source assets dir> <output dir> [strength] [red|silver]

Only frame_* (corners) and crest_* (skulls) are touched. The stain fades to nothing before each piece's
edges, so it meets the plain edge strips without a seam, and the gold's light and texture stay underneath.
"""
import os
import sys

import numpy as np
from PIL import Image, ImageFilter


def smooth(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def stain(path, out_path, strength, colour="red"):
    img = Image.open(path).convert("RGBA")
    a = np.array(img).astype(float)
    rgb, al = a[..., :3], a[..., 3] / 255
    h, w = al.shape
    lum = (0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]) / 255
    yy, xx = np.mgrid[0:h, 0:w]
    name = os.path.basename(path)
    if colour == "silver":
        # silver sits close to the blue, so an even stain reads well
        tone = 0.7 + 0.3 * np.clip(1 - np.abs(lum - 0.4) / 0.4, 0, 1)
        if name.startswith("crest_"):
            d = np.hypot((xx - w / 2) / (w / 2), (yy - h / 2) / (h / 2))
            fade = 1 - smooth((d - 0.25) / 0.7)
        else:
            cx = 0 if ("_tl" in name or "_bl" in name) else w
            cy = 0 if ("_tl" in name or "_tr" in name) else h
            d = np.hypot((xx - cx) / w, (yy - cy) / h)
            fade = 1 - smooth((d - 0.15) / 0.85)
    else:
        # red on bronze shows every edge, so: stain the raised metal (the lit parts of the skull and
        # filigree), not the dark plate behind the title, and fade out gradually over the whole piece.
        tone = smooth((lum - 0.09) / 0.26)
        if name.startswith("crest_"):
            sy = 0.35 if "crest_top" in name else 0.6     # centre on the skull
            d = np.hypot((xx - w / 2) / (w / 2), (yy - h * sy) / (h * 0.75))
            fade = (1 - smooth(d / 1.05)) ** 1.2
        else:
            cx = 0 if ("_tl" in name or "_bl" in name) else w
            cy = 0 if ("_tl" in name or "_tr" in name) else h
            d = np.hypot((xx - cx) / w, (yy - cy) / h)
            fade = (1 - smooth(d / 1.0)) ** 1.2
    wgt = np.clip(strength * fade * tone, 0, 0.9)
    blur = max(2, min(h, w) / (40 if colour == "silver" else 18))
    wgt = np.array(Image.fromarray((wgt * 255).astype(np.uint8)).filter(
        ImageFilter.GaussianBlur(blur))).astype(float) / 255 * al
    if colour == "silver":            # bright, cool, nearly colourless metal; keeps the light and texture
        v = lum * 255 * 1.25 + 22
        stained = np.stack([v * 0.97, v * 0.99, v * 1.03], -1)
    else:                             # blood-red
        stained = np.stack([rgb[..., 0] * 1.05 + 18, rgb[..., 1] * 0.38, rgb[..., 2] * 0.34], -1)
    out = rgb * (1 - wgt[..., None]) + np.clip(stained, 0, 255) * wgt[..., None]
    o = np.concatenate([out, a[..., 3:]], -1).round().astype(np.uint8)
    key = (o[..., :3] == [3, 2, 1]).all(-1) & (o[..., 3] > 0)
    o[key, :3] = [4, 3, 2]
    Image.fromarray(o).save(out_path)


def main(src, dst, strength=1.0, colour="red"):
    os.makedirs(dst, exist_ok=True)
    for f in os.listdir(src):
        p = os.path.join(src, f)
        if not os.path.isfile(p):
            continue
        if f.endswith(".png") and (f.startswith("frame_") or f.startswith("crest_")):
            stain(p, os.path.join(dst, f), strength, colour)
        else:
            with open(p, "rb") as i, open(os.path.join(dst, f), "wb") as o:
                o.write(i.read())


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2], float(sys.argv[3]) if len(sys.argv) > 3 else 1.0,
         sys.argv[4] if len(sys.argv) > 4 else "red")
