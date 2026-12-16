"""Blend the ends of the corner and skull pieces into the plain edge strips next to them.

The corner and skull art carries its own copy of the title bar and frame moulding, and it doesn't quite
match the 1-pixel edge strips the window stretches between them (a slightly different glow and grain).
That shows as a faint box where each piece ends, more so once the pieces are recoloured. This fades the
last stretch of each piece, inside the edge strip's rows or columns only, into exactly what the strip
shows there, so the piece ends on the strip's own pixels and there's no line. The skull pieces also fade
to transparent at their ends on the bar's rows, so they melt into whatever is under them (the plain bar,
or a corner piece on a narrow window like the quick menu).

    py tools/blend_frame_ends.py <frame art dir> [band]

band: how much of each piece's end is blended, as a fraction of its width or height (default 0.3).
Works in place on frame_tl/tr/bl/br and crest_top/bottom at every size in frame.json.
"""
import json
import os
import sys

import numpy as np
from PIL import Image


def smooth(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def _load(d, stem, pct):
    p = os.path.join(d, f"{stem}.png" if pct == "100" else f"{stem}@{pct}.png")
    return (p, np.array(Image.open(p).convert("RGBA")).astype(float)) if os.path.exists(p) else (p, None)


def _blend(piece, ref, wgt):
    """Pull piece toward ref where wgt > 0 and both are opaque."""
    w = (wgt * (ref[..., 3] > 0) * (piece[..., 3] > 0))[..., None]
    out = piece.copy()
    out[..., :3] = piece[..., :3] * (1 - w) + ref[..., :3] * w
    return out


def _save(path, a):
    o = a.round().clip(0, 255).astype(np.uint8)
    key = (o[..., :3] == [3, 2, 1]).all(-1) & (o[..., 3] > 0)
    o[key, :3] = [4, 3, 2]
    Image.fromarray(o).save(path)


def _row_ref(strip, offset, h, w):
    """What a 1-px-wide horizontal strip shows behind a piece whose row r sits on strip row r + offset."""
    ref = np.zeros((h, w, 4))
    for r in range(h):
        sr = r + offset
        if 0 <= sr < strip.shape[0]:
            ref[r, :, :] = strip[sr, 0, :]
    return ref


def _col_ref(strip, offset, h, w):
    ref = np.zeros((h, w, 4))
    for c in range(w):
        sc = c + offset
        if 0 <= sc < strip.shape[1]:
            ref[:, c, :] = strip[0, sc, :]
    return ref


def run(d, band=0.3):
    meta = json.load(open(os.path.join(d, "frame.json"), encoding="utf-8"))
    for pct, sz in meta["sizes"].items():
        m = sz["margin"]
        _, et = _load(d, "edge_t", pct)
        _, eb = _load(d, "edge_b", pct)
        _, el = _load(d, "edge_l", pct)
        _, er = _load(d, "edge_r", pct)
        if any(x is None for x in (et, eb, el, er)):
            continue
        for stem in ("frame_tl", "frame_tr", "frame_bl", "frame_br"):
            p, a = _load(d, stem, pct)
            if a is None:
                continue
            h, w = a.shape[:2]
            xs = np.arange(w)[None, :] / max(1, w - 1)
            ys = np.arange(h)[:, None] / max(1, h - 1)
            left, top = stem.endswith("l"), stem in ("frame_tl", "frame_tr")
            # along the horizontal strip: the inner end is away from the corner
            hx = xs if left else 1 - xs                        # 0 at the outer corner, 1 at the inner end
            wh = smooth((hx - (1 - band)) / band) * np.ones((h, 1))
            hstrip = et if top else eb
            hoff = 0 if top else hstrip.shape[0] - h           # top strips line up at the top, bottom at the bottom
            a = _blend(a, _row_ref(hstrip, hoff, h, w), wh)
            vy = ys if top else 1 - ys
            wv = smooth((vy - (1 - band)) / band) * np.ones((1, w))
            vstrip = el if left else er
            voff = 0 if left else vstrip.shape[1] - w
            a = _blend(a, _col_ref(vstrip, voff, h, w), wv)
            _save(p, a)
        for stem, strip in (("crest_top", et), ("crest_bottom", eb)):
            p, a = _load(d, stem, pct)
            if a is None:
                continue
            h, w = a.shape[:2]
            anc = sz[stem]["anchor_y"]
            # crest row r sits on window row (edge - anchor_y + r): top strip row r + m - anchor_y,
            # bottom strip row r + strip height - anchor_y - m
            off = (m - anc) if stem == "crest_top" else (strip.shape[0] - anc - m)
            # The skull piece's copy of the bar can stop short of the image's edges (transparent margin),
            # so measure each row from the centre to where that row's opaque pixels end.
            wgt = np.zeros((h, w))
            cols = np.arange(w)
            for r in range(h):
                opaque = np.nonzero(a[r, :, 3] > 0)[0]
                if len(opaque) < 3:
                    continue
                lo, hi = opaque.min(), opaque.max()
                mid = (lo + hi) / 2
                half = max(1.0, (hi - lo) / 2)
                xs = np.abs(cols - mid) / half                                # 0 centre, 1 at this row's ends
                wgt[r] = smooth((xs - (1 - band)) / band)
            ref = _row_ref(strip, off, h, w)
            a = _blend(a, ref, wgt)
            # On a narrow window the skull's ends can sit over a corner piece instead of the plain bar, so
            # matching the bar isn't enough there: also fade the skull's copy of the bar out to transparent
            # at its ends (only on the bar's rows), so whatever is underneath shows through.
            on_bar = (ref[..., 3] > 0).astype(float)
            a[..., 3] = a[..., 3] * (1 - wgt * on_bar)
            _save(p, a)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    run(sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 0.3)
