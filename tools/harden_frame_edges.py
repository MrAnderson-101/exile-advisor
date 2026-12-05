"""
Make the outer edges of the frame art crisp (fully opaque or fully clear).

Windows can only make one exact colour see-through, so a soft, half-transparent edge pixel gets blended
with that colour and shows as a dark speck around the frame (most visible on light backgrounds). This
removes the half-transparent pixels on the OUTSIDE of the frame only; the corner webs, which sit over the
window's dark inside, keep their soft edges. It also nudges any art pixel that is exactly the see-through
colour (#030201) by one shade, or Windows would punch a hole there (on a stretched edge strip, a line
the whole length of the window). Run after tools/extract_frame_art.py:

    python tools/harden_frame_edges.py
"""
from __future__ import annotations

import json
import os

import numpy as np
from PIL import Image

ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")
THRESHOLD = 128
KEY = (3, 2, 1)          # must match KEY in exile_advisor.py
SAFE = (4, 3, 2)         # one shade off: looks identical, never see-through


def no_key_pixels(path):
    """Shift visible pixels that are exactly the see-through colour. Returns how many were changed."""
    a = np.array(Image.open(path).convert("RGBA"))
    hit = (a[..., :3] == KEY).all(-1) & (a[..., 3] > 0)
    if hit.any():
        a[hit, :3] = SAFE
        Image.fromarray(a).save(path)
    return int(hit.sum())


def harden(path, outside):
    im = Image.open(path).convert("RGBA")
    a = np.array(im)
    al = a[..., 3]
    mask = outside(al.shape[0], al.shape[1])
    hard = np.where(al >= THRESHOLD, 255, 0).astype(np.uint8)
    a[..., 3] = np.where(mask, hard, al)
    Image.fromarray(a).save(path)


def main():
    sizes = json.load(open(os.path.join(ASSETS, "frame.json")))["sizes"]
    for pct, fm in sizes.items():
        suf = "" if pct == "100" else f"@{pct}"
        m, L, R, T, B = fm["margin"], fm["side_l"], fm["side_r"], fm["side_t"], fm["side_b"]

        def everywhere(h, w):
            return np.ones((h, w), bool)

        def corner(kind):
            def f(h, w):
                yy, xx = np.mgrid[0:h, 0:w]
                left, right = xx < m + L, xx >= w - m - R
                top, bottom = yy < m + T, yy >= h - m - B
                return {"tl": left | top, "tr": right | top, "bl": left | bottom, "br": right | bottom}[kind]
            return f
        for k in ("edge_t", "edge_b", "edge_l", "edge_r", "crest_top", "crest_bottom"):
            p = os.path.join(ASSETS, f"{k}{suf}.png")
            if os.path.exists(p):
                harden(p, everywhere)
        for k in ("tl", "tr", "bl", "br"):
            p = os.path.join(ASSETS, f"frame_{k}{suf}.png")
            if os.path.exists(p):
                harden(p, corner(k))
    fixed = sum(no_key_pixels(os.path.join(ASSETS, f)) for f in os.listdir(ASSETS) if f.endswith(".png"))
    print(f"frame edges hardened; {fixed} see-through-coloured pixels fixed")


if __name__ == "__main__":
    main()
