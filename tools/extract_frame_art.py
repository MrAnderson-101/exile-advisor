"""
After extracting, run tools/harden_frame_edges.py to make the art's outer edges crisp (no dark halo on
Windows, where only one exact colour can be see-through).

Exile Advisor - cuts the panel frame into pieces from one clean template and writes every
size the app uses, plus assets/frame.json with the measurements to line the pieces up.

    python tools/extract_frame_art.py

Source: tools/reference/frame_template.jpg, an AI-generated frame on a pure black background
supplied by the project owner. Pieces:
  frame_tl/tr/bl/br - corners with their flourishes (the bottom ones carry the web ornament inside)
  edge_t/b/l/r      - one-pixel strips across the frame (and title plate), stretched by the app
  crest_top         - top skull with tendrils, plus the title plate's centre glow beneath it
  crest_bottom      - bottom skull with its wings
Transparency comes from how far a pixel is from the black background, and the colour is corrected
for it, so the pieces look the same over the game and have soft edges on light backgrounds.
Needs numpy and Pillow (only to make the art, not to run the tool).
"""
import json
import os

import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "reference", "frame_template.jpg")
OUT = os.environ.get("ART_OUT") or os.path.join(os.path.dirname(HERE), "assets")
SIZES = [100, 125, 150, 175, 200, 250, 300]
SCALE = 0.62                     # 100% in the app = this x the template

# Measured on the template (pixels)
OUTER = {"x0": 36, "y0": 66, "x1": 797, "y1": 1150}      # frame's outer edge (x1/y1 = first pixel past it);
                                                         # the soft shadow below it stays soft
INNER = {"x0": 53, "y0": 147, "x1": 778, "y1": 1134}     # the panel's inside (x1/y1 = first pixel past it)
TITLE = {"y0": 84, "y1": 137}                            # title plate rows
MARGIN = 26                                              # room outside the frame for flourishes
CORNER = 200                                             # corner piece size, measured from the outer corner incl. margin
TOP_SKULL = {"x": 419, "box": (262, 0, 576, INNER["y0"])}
BOT_SKULL = {"x": 415, "cy": 1152, "rx": 52, "ry": 47, "top": 1106, "box": (290, 1095, 550, 1248)}
FADE = 30                                                # crest pieces fade into the plain strips at their sides


def load():
    return np.asarray(Image.open(SRC).convert("RGB")).astype(np.float32)


def keyed(rgb, soft=14.0):
    """Alpha from distance to black; colour divided by alpha so it composites back to the same look on black.
    Inside an object's outline (skull eye sockets, dark iron between highlights) it stays solid, so dark
    details don't turn see-through on light backgrounds."""
    v = rgb.max(-1)
    al = np.clip((v - 2) / soft, 0, 1)
    solid = ndimage.binary_closing(al > 0.35, iterations=3)
    solid = ndimage.binary_fill_holes(solid)
    solid = ndimage.binary_erosion(solid, iterations=1)       # keep the outline itself soft
    al = np.where(solid, 1.0, al)
    out = np.where(solid[..., None], rgb, rgb / np.maximum(al, 1e-3)[..., None])
    return np.clip(out, 0, 255), al


def masks(x0, y0, h, w):
    yy, xx = np.mgrid[y0:y0 + h, x0:x0 + w]
    o, i = OUTER, INNER
    in_outer = (xx >= o["x0"]) & (xx < o["x1"]) & (yy >= o["y0"]) & (yy < o["y1"])
    in_inner = (xx >= i["x0"]) & (xx < i["x1"]) & (yy >= i["y0"]) & (yy < i["y1"])
    return xx, yy, in_outer & ~in_inner, in_inner          # frame band, panel inside


def web(rgb):
    """The web ornament inside the bottom corners: whatever is brighter than the panel's own dark fill."""
    lum = rgb.mean(-1)
    return np.clip((lum - 23) / 16, 0, 1)


def piece(a, x0, y0, x1, y1, inside="none", skull=None):
    rgb = a[y0:y1, x0:x1]
    col, al = keyed(rgb)
    xx, yy, band, inner = masks(x0, y0, y1 - y0, x1 - x0)
    col = np.where(band[..., None], rgb, col)
    al = np.where(band, 1.0, al)                           # the frame itself is solid (its dark grooves too)
    if inside == "web":
        al = np.where(inner, web(rgb), al)
        col = np.where(inner[..., None], rgb, col)
    elif inside == "skull" and skull:
        d = np.sqrt(((xx - skull["x"]) / skull["rx"]) ** 2 + ((yy - skull["cy"]) / skull["ry"]) ** 2)
        sk = np.clip((1 - d) * 12, 0, 1) * np.clip((rgb.max(-1) - 18) / 10, 0, 1)
        al = np.where(inner, sk, al)
        col = np.where(inner[..., None], rgb, col)
    else:
        al = np.where(inner, 0.0, al)
    return Image.fromarray(np.dstack([col, al * 255]).astype(np.uint8), "RGBA")


def side_fade(img, rows_from, rows_to):
    """Fade a crest piece's sides within the given rows so it blends into the stretched strips."""
    arr = np.asarray(img).astype(np.float32).copy()
    w = arr.shape[1]
    ramp = np.clip(np.minimum(np.arange(w), w - 1 - np.arange(w)) / FADE, 0, 1)
    arr[rows_from:rows_to, :, 3] *= ramp[None, :]
    return Image.fromarray(arr.astype(np.uint8), "RGBA")


def build(a):
    o, i, m, C = OUTER, INNER, MARGIN, CORNER
    p = {}
    p["frame_tl.png"] = piece(a, o["x0"] - m, o["y0"] - m, o["x0"] - m + C, o["y0"] - m + C)
    p["frame_tr.png"] = piece(a, o["x1"] + m - C, o["y0"] - m, o["x1"] + m, o["y0"] - m + C)
    p["frame_bl.png"] = piece(a, o["x0"] - m, o["y1"] + m - C, o["x0"] - m + C, o["y1"] + m, inside="web")
    p["frame_br.png"] = piece(a, o["x1"] + m - C, o["y1"] + m - C, o["x1"] + m, o["y1"] + m, inside="web")
    # strips: averaged along plain stretches of each side
    def strip(x0, y0, x1, y1, axis):
        img = np.asarray(piece(a, x0, y0, x1, y1)).astype(np.float32)
        return Image.fromarray(img.mean(axis, keepdims=True).astype(np.uint8), "RGBA")
    p["edge_l.png"] = strip(o["x0"] - m, 400, i["x0"], 900, 0)
    p["edge_r.png"] = strip(i["x1"], 400, o["x1"] + m, 900, 0)
    p["edge_t.png"] = strip(170, o["y0"] - m, 240, i["y0"], 1)
    p["edge_b.png"] = strip(200, i["y1"], 280, o["y1"] + m, 1)
    tx0, ty0, tx1, ty1 = TOP_SKULL["box"]
    ct = piece(a, tx0, ty0, tx1, ty1)
    p["crest_top.png"] = side_fade(ct, o["y0"] - ty0, ty1 - ty0)
    bx0, by0, bx1, by1 = BOT_SKULL["box"]
    cb = piece(a, bx0, by0, bx1, by1, inside="skull", skull=BOT_SKULL)
    p["crest_bottom.png"] = side_fade(cb, i["y1"] - by0, o["y1"] - by0)
    meta = {"crest_top": {"anchor_x": TOP_SKULL["x"] - tx0, "anchor_y": o["y0"] - ty0},
            "crest_bottom": {"anchor_x": BOT_SKULL["x"] - bx0, "anchor_y": o["y1"] - by0,
                             "dome": o["y1"] - BOT_SKULL["top"]}}
    return p, meta


def resize(img, f, name):
    w, h = img.size
    if name in ("edge_l.png", "edge_r.png"):
        return img.resize((max(1, round(w * f)), 1), Image.LANCZOS)
    if name in ("edge_t.png", "edge_b.png"):
        return img.resize((1, max(1, round(h * f))), Image.LANCZOS)
    out = img.resize((max(1, round(w * f)), max(1, round(h * f))), Image.LANCZOS)
    if f > 1.3:
        out = out.filter(ImageFilter.UnsharpMask(radius=1.0, percent=40, threshold=2))
    return out


def web_size(bl, br, m, side_l, side_r, side_b):
    """How far the bottom corners' web ornament reaches inside the frame (height, width), so the
    window body can stop above it instead of covering it."""
    hs, ws = [0], [0]
    for img, flip in ((bl, False), (br, True)):
        al = np.asarray(img)[..., 3]
        h, w = al.shape
        inner = al[:h - m - side_b, m + side_l:] if not flip else al[:h - m - side_b, :w - m - side_r][:, ::-1]
        solid = inner > 100
        rows = np.where(solid.sum(axis=1) > 3)[0]
        cols = np.where(solid.sum(axis=0) > 3)[0]
        if len(rows):
            hs.append(int(inner.shape[0] - rows.min()))
        if len(cols):
            ws.append(int(cols.max() + 1))
    return max(hs), max(ws)


def main():
    a = load()
    pieces, meta = build(a)
    os.makedirs(OUT, exist_ok=True)
    for f in os.listdir(OUT):
        if f.endswith(".png") or f == "frame.json":
            os.remove(os.path.join(OUT, f))
    o, i, m = OUTER, INNER, MARGIN
    sizes = {}
    for pct in SIZES:
        f = SCALE * pct / 100
        for name, img in pieces.items():
            resize(img, f, name).save(os.path.join(OUT, name if pct == 100 else f"{name[:-4]}@{pct}.png"))
        sizes[str(pct)] = {
            "margin": round(m * f),
            "side_l": round((i["x0"] - o["x0"]) * f), "side_r": round((o["x1"] - i["x1"]) * f),
            "side_t": round((i["y0"] - o["y0"]) * f), "side_b": round((o["y1"] - i["y1"]) * f),
            "corner": round(CORNER * f),
            "title_y0": round((TITLE["y0"] - o["y0"]) * f), "title_y1": round((TITLE["y1"] - o["y0"]) * f),
            "title_x_l": round((i["x0"] - o["x0"]) * f), "title_x_r": round((o["x1"] - i["x1"]) * f),
            "crest_top": {k: round(v * f) for k, v in meta["crest_top"].items()},
            "crest_bottom": {k: round(v * f) for k, v in meta["crest_bottom"].items()},
        }
        sz = sizes[str(pct)]
        sz["web_h"], sz["web_w"] = web_size(resize(pieces["frame_bl.png"], f, "frame_bl.png"),
                                            resize(pieces["frame_br.png"], f, "frame_br.png"),
                                            sz["margin"], sz["side_l"], sz["side_r"], sz["side_b"])
    with open(os.path.join(OUT, "frame.json"), "w") as fh:
        json.dump({"sizes": sizes, "source": "frame template supplied by the project owner"}, fh, indent=1)
    print("wrote", len(pieces) * len(SIZES), "images to", OUT)


if __name__ == "__main__":
    main()
