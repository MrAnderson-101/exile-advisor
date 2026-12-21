"""Draw the example background picture (assets/backgrounds/example_ruins.png).

Original art made entirely by this script (no game art): a ruined cathedral on a ridge under a blood moon,
with fog and drifting embers. Wide and short, because the tool shows it as a banner and crops it to the
window. Needs cairocffi, numpy and Pillow (only to make the picture, not to run the tool).

    python tools/make_example_background.py
"""
import math
import os
import random

import cairocffi as cairo
import numpy as np
from PIL import Image, ImageFilter

W, H = 3480, 420
OUT_W, OUT_H = 2824, 300     # 2× the banner at 100% UI size, so plain Tk can halve it exactly
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets", "backgrounds", "example_ruins.png")
rng = random.Random(7)


def surface():
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    return s, cairo.Context(s)


def to_np(s):
    a = np.frombuffer(s.get_data(), np.uint8).reshape(H, W, 4).astype(np.float32) / 255
    return a[..., [2, 1, 0, 3]]          # BGRA -> RGBA (premultiplied)


def over(dst, src):
    """src over dst, both premultiplied RGBA float arrays."""
    return src + dst * (1 - src[..., 3:4])


def ridge(xs, base, amp, rough, seed):
    r = random.Random(seed)
    ph = [r.random() * 6.28 for _ in range(6)]
    ys = []
    for x in xs:
        y = base
        for i, p in enumerate(ph):
            f = (i + 1) * 0.0013 * (1.8 ** i)
            y += amp / (1.7 ** i) * math.sin(x * f + p)
        y += r.uniform(-rough, rough)
        ys.append(y)
    return ys


def layer_silhouette(ys, colour, alpha=1.0):
    s, c = surface()
    c.move_to(0, H)
    for x, y in zip(range(0, W + 8, 8), ys):
        c.line_to(x, y)
    c.line_to(W, H)
    c.close_path()
    c.set_source_rgba(*colour, alpha)
    c.fill()
    return to_np(s)


def blur(a, r):
    img = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8), "RGBA")
    return np.asarray(img.filter(ImageFilter.GaussianBlur(r))).astype(np.float32) / 255


def main():
    y = np.linspace(0, 1, H)[:, None]
    # sky: near-black at the top, smouldering red-brown at the horizon
    top, mid, low = np.array([0.03, 0.025, 0.03]), np.array([0.16, 0.05, 0.04]), np.array([0.42, 0.13, 0.06])
    t = np.clip(y / 0.78, 0, 1)
    sky = np.where(t < 0.6, top + (mid - top) * (t / 0.6), mid + (low - mid) * ((t - 0.6) / 0.4))
    img = np.ones((H, W, 4), np.float32)
    img[..., :3] = np.broadcast_to(sky[:, None, :], (H, W, 3))
    noise = np.random.default_rng(3).normal(0, 0.012, (H, W, 1))
    img[..., :3] = np.clip(img[..., :3] + noise, 0, 1)

    # blood moon with a soft glow
    mx, my, mr = int(W * 0.72), int(H * 0.30), 62
    s, c = surface()
    g = cairo.RadialGradient(mx, my, 0, mx, my, mr * 5)
    g.add_color_stop_rgba(0, 0.95, 0.45, 0.25, 0.55)
    g.add_color_stop_rgba(0.25, 0.75, 0.22, 0.12, 0.25)
    g.add_color_stop_rgba(1, 0.4, 0.08, 0.05, 0)
    c.set_source(g); c.paint()
    disc = cairo.RadialGradient(mx - 18, my - 18, 4, mx, my, mr)
    disc.add_color_stop_rgba(0, 1.0, 0.78, 0.55, 1)
    disc.add_color_stop_rgba(0.7, 0.92, 0.48, 0.28, 1)
    disc.add_color_stop_rgba(1, 0.78, 0.30, 0.16, 1)
    c.arc(mx, my, mr, 0, 2 * math.pi); c.set_source(disc); c.fill()
    for _ in range(9):                                   # craters
        a, d = rng.uniform(0, 6.28), rng.uniform(0, mr * 0.7)
        cr = rng.uniform(6, 16)
        cg = cairo.RadialGradient(mx + d * math.cos(a), my + d * math.sin(a), 0,
                                  mx + d * math.cos(a), my + d * math.sin(a), cr)
        cg.add_color_stop_rgba(0, 0.62, 0.24, 0.13, 0.18)
        cg.add_color_stop_rgba(1, 0.62, 0.24, 0.13, 0)
        c.arc(mx + d * math.cos(a), my + d * math.sin(a), cr, 0, 6.28)
        c.set_source(cg); c.fill()
    img = over(img, to_np(s))

    xs = list(range(0, W + 8, 8))
    # far mountains, then fog, then nearer hills
    img = over(img, layer_silhouette(ridge(xs, H * 0.62, 38, 1.5, 1), (0.20, 0.08, 0.07)))
    fog = np.zeros_like(img)
    band = np.exp(-((y - 0.70) / 0.06) ** 2)[..., None]
    fog[..., :3] = np.array([0.55, 0.22, 0.14]) * band * 0.35
    fog[..., 3:4] = band * 0.35
    img = over(img, fog)
    img = over(img, layer_silhouette(ridge(xs, H * 0.72, 30, 2, 2), (0.10, 0.045, 0.04)))

    # the ruined cathedral on a ridge (centre-left), cut out in near-black
    s, c = surface()
    c.set_source_rgba(0.035, 0.02, 0.02, 1)
    base = H * 0.84
    cx = W * 0.40
    c.move_to(cx - 420, H); c.curve_to(cx - 260, base + 10, cx - 120, base - 6, cx, base - 8)
    c.curve_to(cx + 140, base - 6, cx + 300, base + 14, cx + 520, H); c.close_path(); c.fill()

    floor = base - 6

    def arch_hole(x0, w, y_bottom, y_spring, rise):
        xm, x1 = x0 + w / 2, x0 + w
        c.move_to(x0, y_bottom)
        c.line_to(x0, y_spring)
        c.curve_to(x0, y_spring - rise * 0.55, xm - w * 0.12, y_spring - rise, xm, y_spring - rise)
        c.curve_to(xm + w * 0.12, y_spring - rise, x1, y_spring - rise * 0.55, x1, y_spring)
        c.line_to(x1, y_bottom)
        c.close_path()

    # the nave wall: a ruined arcade, its top broken off unevenly, with pointed-arch openings cut through
    left, right = cx - 290, cx + 240
    c.new_path()
    c.move_to(left, floor)
    tops = [(left, floor - 150), (left + 60, floor - 158), (left + 110, floor - 146), (left + 150, floor - 166),
            (left + 210, floor - 150), (left + 260, floor - 128), (left + 300, floor - 140), (left + 330, floor - 104),
            (left + 380, floor - 112), (left + 420, floor - 70), (left + 470, floor - 82), (right, floor - 40)]
    for tx, ty in tops:
        c.line_to(tx, ty)
    c.line_to(right, floor)
    c.close_path()
    bay = 64
    for i in range(8):
        x0 = left + 18 + i * bay
        h = 150 - i * 12
        arch_hole(x0, bay - 22, floor, floor - h * 0.45, h * 0.32)
    c.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
    c.fill()
    c.set_fill_rule(cairo.FILL_RULE_WINDING)
    # buttresses
    for i in range(0, 8, 2):
        bx = left + 6 + i * bay
        c.move_to(bx, floor); c.line_to(bx, floor - 120 + i * 9); c.line_to(bx + 12, floor - 96 + i * 9)
        c.line_to(bx + 16, floor); c.close_path(); c.fill()
    # the west tower: tapered, with a broken top and a rose window
    tx = cx - 370
    c.move_to(tx - 34, floor); c.line_to(tx - 30, floor - 200); c.line_to(tx - 22, floor - 210)
    c.line_to(tx - 20, floor - 262); c.line_to(tx - 6, floor - 300); c.line_to(tx + 4, floor - 276)
    c.line_to(tx + 12, floor - 288); c.line_to(tx + 20, floor - 232); c.line_to(tx + 22, floor - 210)
    c.line_to(tx + 30, floor - 200); c.line_to(tx + 34, floor); c.close_path()
    c.arc(tx, floor - 150, 14, 0, 2 * math.pi)
    arch_hole(tx - 10, 20, floor - 16, floor - 60, 22)
    c.set_fill_rule(cairo.FILL_RULE_EVEN_ODD); c.fill(); c.set_fill_rule(cairo.FILL_RULE_WINDING)
    c.set_line_width(4)
    for a in range(0, 360, 45):
        c.move_to(tx, floor - 150)
        c.line_to(tx + 14 * math.cos(math.radians(a)), floor - 150 + 14 * math.sin(math.radians(a)))
    c.stroke()
    # rubble along the floor
    for _ in range(40):
        rx = cx + rng.uniform(-360, 300)
        rw = rng.uniform(6, 22)
        c.rectangle(rx, floor - rng.uniform(2, 12), rw, rw * 0.6); c.fill()
    img = over(img, to_np(s))

    # moonlit rim on the ruins: a faint warm edge on the right-hand side of each shape
    rim = to_np(s)
    shift = np.roll(rim[..., 3], -3, axis=1)
    edge = np.clip(rim[..., 3] - shift, 0, 1)[..., None] * 0.5
    glow = np.zeros_like(img)
    glow[..., :3] = np.array([0.85, 0.35, 0.18]) * edge
    glow[..., 3:4] = edge
    img = over(img, glow)

    # dead trees on the left, branching
    s, c = surface()
    c.set_source_rgba(0.02, 0.012, 0.012, 1)
    c.set_line_cap(cairo.LINE_CAP_ROUND)

    def branch(x, y, ang, length, width, depth):
        if depth == 0 or length < 4:
            return
        x2, y2 = x + length * math.cos(ang), y - length * math.sin(ang)
        c.set_line_width(width); c.move_to(x, y); c.line_to(x2, y2); c.stroke()
        for _ in range(2 if depth > 2 else rng.choice([1, 2])):
            branch(x2, y2, ang + rng.uniform(-0.75, 0.75), length * rng.uniform(0.6, 0.78), width * 0.68, depth - 1)
    branch(W * 0.19, H + 4, math.pi / 2 + 0.08, 120, 15, 8)
    branch(W * 0.225, H + 4, math.pi / 2 - 0.12, 92, 11, 7)
    branch(W * 0.80, H + 4, math.pi / 2 + 0.15, 100, 12, 7)
    # foreground ground
    c.move_to(0, H)
    for x, yy in zip(xs, ridge(xs, H * 0.93, 10, 3, 5)):
        c.line_to(x, yy)
    c.line_to(W, H); c.close_path(); c.fill()
    img = over(img, to_np(s))

    # low fog drifting in front of the ruins
    s, c = surface()
    for _ in range(26):
        fx, fy = rng.uniform(-100, W), H * rng.uniform(0.86, 1.0)
        g = cairo.RadialGradient(fx, fy, 0, fx, fy, rng.uniform(120, 260))
        g.add_color_stop_rgba(0, 0.45, 0.20, 0.14, 0.12)
        g.add_color_stop_rgba(1, 0.45, 0.20, 0.14, 0)
        c.save(); c.translate(fx, fy); c.scale(3.2, 0.55); c.translate(-fx, -fy)
        c.set_source(g); c.paint(); c.restore()
    img = over(img, blur(to_np(s), 8))

    # embers rising
    s, c = surface()
    for _ in range(140):
        ex, ey = rng.uniform(0, W), H * rng.uniform(0.25, 1.0)
        r = rng.uniform(0.8, 2.4)
        a = rng.uniform(0.35, 0.95) * (1 - ey / H * 0.4)
        g = cairo.RadialGradient(ex, ey, 0, ex, ey, r * 4)
        g.add_color_stop_rgba(0, 1.0, 0.70, 0.35, a)
        g.add_color_stop_rgba(0.3, 1.0, 0.45, 0.15, a * 0.5)
        g.add_color_stop_rgba(1, 1.0, 0.3, 0.1, 0)
        c.arc(ex, ey, r * 4, 0, 6.28); c.set_source(g); c.fill()
    img = over(img, to_np(s))

    # vignette, darkest at the edges and along the bottom where text sits
    xx = np.linspace(-1, 1, W)[None, :]
    v = 1 - 0.55 * np.clip((xx ** 2) * 0.9 + ((y - 0.45) * 1.4) ** 2 - 0.25, 0, 1)
    img[..., :3] *= v[..., None]
    out = (np.clip(img[..., :3], 0, 1) * 255).astype(np.uint8)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    im = Image.fromarray(out, "RGB").crop((0, 30, W, 400))          # sky above the moon to the ground
    im = im.resize((OUT_W, OUT_H), Image.LANCZOS)
    im.save(OUT, optimize=False)
    print("wrote", OUT, im.size)


if __name__ == "__main__":
    main()
