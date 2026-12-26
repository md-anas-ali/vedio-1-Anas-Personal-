"""Hand-drawn-style detail: leaf-by-leaf canopies, barked trunks, roots in the soil, grain and rocks.
Expensive parts are drawn once, cached as images, then only transformed each frame."""
from __future__ import annotations

import math

import numpy as np
import skia
from PIL import Image

from .draw import OUTLINE, fill, ltrb, lerp, mix, noise, poly, rgb, stroke

LEAF_SETS = [((34, 92, 76), (70, 146, 96), (160, 208, 112)),    # green
             ((40, 84, 90), (64, 132, 120), (140, 200, 150)),   # pine-teal
             ((128, 58, 70), (196, 96, 76), (246, 172, 96))]    # autumn
_cache: dict = {}
ENABLED = True  # --art flat switches the detail layer off


def canopy(seed: int, kind: int) -> skia.Image:
    """A 560x460 crown made of clusters of individual leaves, lit from the top left."""
    key = ("canopy", seed % 6, kind)
    if key in _cache:
        return _cache[key]
    dark, mid, light = LEAF_SETS[kind]
    surface = skia.Surface(560, 460)
    c = surface.getCanvas()
    clusters = [(280, 250, 128), (160, 290, 92), (405, 285, 96), (200, 175, 98), (355, 165, 104), (282, 120, 84), (105, 245, 58), (465, 235, 62)]
    clusters = [(x + (noise(seed + i) - .5) * 34, y + (noise(seed + i * 3) - .5) * 30, r) for i, (x, y, r) in enumerate(clusters)]
    for x, y, r in clusters:
        c.drawCircle(x, y, r + 6, fill(OUTLINE))
    for x, y, r in clusters:
        c.drawCircle(x, y, r, fill(rgb(dark)))
    n = 0
    for x, y, r in sorted(clusters, key=lambda q: q[1], reverse=True):
        for _ in range(int(r * 3.4)):
            n += 1
            a, d = noise(seed + n * 1.7) * math.tau, math.sqrt(noise(seed + n * 2.9)) * r * 1.06
            lx, ly = x + math.cos(a) * d, y + math.sin(a) * d
            lit = max(0.0, min(1.0, 0.5 - (lx - x) / (2.4 * r) - (ly - y) / (1.5 * r) + (noise(n) - .5) * .5))
            col = mix(dark, mid, lit * 2) if lit < .5 else mix(mid, light, lit * 2 - 1)
            c.save()
            c.translate(lx, ly)
            c.rotate(noise(n * 4.3) * 360)
            size = 9 + noise(n * 6.1) * 7
            leaf = skia.Path()
            leaf.moveTo(-size, 0)
            leaf.quadTo(0, -size * .75, size, 0)
            leaf.quadTo(0, size * .75, -size, 0)
            c.drawPath(leaf, fill(rgb(col)))
            c.drawPath(leaf, stroke(rgb(OUTLINE_RGB, .38), 1.4))
            c.restore()
    _cache[key] = surface.makeImageSnapshot()
    return _cache[key]


OUTLINE_RGB = (20, 16, 34)


def _tapered(canvas, p0, p1, p2, w0, w1, color, shade):
    """A curved branch or root that thins from w0 to w1."""
    left, right = [], []
    for i in range(17):
        k = i / 16
        x = (1 - k) ** 2 * p0[0] + 2 * (1 - k) * k * p1[0] + k * k * p2[0]
        y = (1 - k) ** 2 * p0[1] + 2 * (1 - k) * k * p1[1] + k * k * p2[1]
        dx = 2 * (1 - k) * (p1[0] - p0[0]) + 2 * k * (p2[0] - p1[0])
        dy = 2 * (1 - k) * (p1[1] - p0[1]) + 2 * k * (p2[1] - p1[1])
        d = math.hypot(dx, dy) or 1.0
        w = lerp(w0, w1, k) / 2
        left.append((x - dy / d * w, y + dx / d * w))
        right.append((x + dy / d * w, y - dx / d * w))
    path = poly(left + right[::-1])
    canvas.drawPath(path, stroke(OUTLINE, 7))
    canvas.drawPath(path, fill(rgb(color)))
    canvas.drawPath(poly(left, close=False), stroke(rgb(shade, .8), max(2.0, w0 * .12)))


BARK, BARK_LIGHT = (132, 90, 84), (200, 142, 112)


def roots(canvas, x, y, seed, growth, reach=250):
    if growth <= .03:
        return
    for i in range(5):
        side = (i - 2) / 2
        end = (x + side * reach * .85 * growth + (noise(seed + i) - .5) * 40, y + reach * growth * (.55 + noise(seed + i * 5) * .6))
        bend = (x + side * reach * .75 * growth, y + reach * growth * .15)
        _tapered(canvas, (x + side * 18, y + 4), bend, end, 30 * growth + 6, 3, BARK, BARK_LIGHT)
        for j in (0.45, 0.72):
            bx = (1 - j) ** 2 * x + 2 * (1 - j) * j * bend[0] + j * j * end[0]
            by = (1 - j) ** 2 * y + 2 * (1 - j) * j * bend[1] + j * j * end[1]
            tip = (bx + (noise(seed + i + j) - .5) * 170 * growth, by + 80 * growth)
            _tapered(canvas, (bx, by), (lerp(bx, tip[0], .6), by + 18), tip, 9 * growth + 2, 1.5, BARK, BARK_LIGHT)


def tree(canvas, x, y, seed, growth, t, wind, kind=0, scale=1.0):
    """growth 0..1: a sapling becomes a full tree as the story progresses."""
    g = .28 + .72 * max(0.0, min(1.0, growth))
    height = 300 * g * scale
    sway = math.sin(t * 1.7 + seed) * (1.2 + wind * 5.5) + wind * 4
    bend = (noise(seed) - .5) * 70 * g
    roots(canvas, x, y, seed, g * scale)
    top = (x + bend + sway * 2.2, y - height)
    _tapered(canvas, (x, y + 8), (x - bend * .6, y - height * .55), top, 58 * g * scale, 20 * g * scale, BARK, BARK_LIGHT)
    for side in (-1, 1):
        base = (x - bend * .15, y - height * (.52 if side < 0 else .66))
        tip = (base[0] + side * 105 * g * scale + sway, base[1] - 85 * g * scale)
        _tapered(canvas, base, (base[0] + side * 60 * g * scale, base[1] - 8), tip, 22 * g * scale, 6, BARK, BARK_LIGHT)
    for k in range(3):
        bx = x + (noise(seed + k) - .5) * 18 * g
        canvas.drawLine(bx, y - height * (.14 + .2 * k), bx + 3, y - height * (.24 + .2 * k), stroke(rgb((70, 44, 54), .8), 3))
    s = .72 * g * scale
    canvas.save()
    canvas.translate(top[0], top[1] + 10)
    canvas.rotate(sway * .7)
    canvas.scale(s, s)
    canvas.drawImage(canopy(seed, kind), -280, -320, skia.SamplingOptions(skia.FilterMode.kLinear))
    canvas.restore()


def grain() -> skia.Shader:
    """Tiling fractal noise that gives flat fills a painted texture."""
    if "grain" not in _cache:
        rng = np.random.default_rng(5)
        total = np.zeros((512, 512), np.float32)
        for cells, weight in ((8, .45), (32, .3), (128, .15), (512, .1)):
            layer = rng.random((cells, cells), dtype=np.float32)
            tiled = Image.fromarray(np.tile(layer, (3, 3)), mode="F").resize((1536, 1536), Image.BICUBIC)  # wraps cleanly
            total += weight * np.asarray(tiled, np.float32)[512:1024, 512:1024]
        total = (total - total.mean()) / (total.std() + 1e-6)
        rgba = np.zeros((512, 512, 4), np.uint8)
        rgba[..., :3] = np.where(total[..., None] > 0, 255, 0)
        rgba[..., 3] = np.clip(np.abs(total) * 11, 0, 32).astype(np.uint8)
        image = skia.Image.fromarray(rgba, colorType=skia.kRGBA_8888_ColorType, alphaType=skia.kUnpremul_AlphaType)
        _cache["grain"] = image.makeShader(skia.TileMode.kRepeat, skia.TileMode.kRepeat,
                                           skia.SamplingOptions(skia.FilterMode.kLinear))
    return _cache["grain"]


def rock(canvas, x, y, r, seed, base):
    pts = [(x + math.cos(i * math.tau / 9) * r * (.8 + noise(seed + i) * .35),
            y + math.sin(i * math.tau / 9) * r * .68 * (.8 + noise(seed + i * 2) * .35)) for i in range(9)]
    path = poly(pts)
    canvas.drawPath(path, fill(rgb(base)))
    canvas.save()
    canvas.clipPath(path, doAntiAlias=True)
    canvas.drawCircle(x - r * .35, y - r * .4, r * .75, fill(rgb((206, 188, 230), .30), r * .18))
    canvas.drawCircle(x + r * .4, y + r * .45, r * .8, fill(rgb((16, 10, 30), .45), r * .2))
    canvas.restore()
    canvas.drawPath(path, stroke(rgb(OUTLINE_RGB, .85), 4))
