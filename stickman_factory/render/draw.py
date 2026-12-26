"""Small skia helpers shared by the renderer."""
from __future__ import annotations

import math
import skia

W, H = 1080, 1920
OUTLINE = 0xFF1A1526


def ltrb(left, top, right, bottom) -> skia.Rect:
    return skia.Rect.MakeLTRB(left, top, right, bottom)


def rgb(c, a: float = 1.0) -> int:
    return skia.Color(int(c[0]), int(c[1]), int(c[2]), int(max(0.0, min(1.0, a)) * 255))


def mix(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


def smooth(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def lerp(a, b, t):
    return a + (b - a) * t


def noise(i: float) -> float:
    """Deterministic pseudo-random 0..1."""
    v = math.sin(i * 127.1 + 311.7) * 43758.5453
    return v - math.floor(v)


def fill(color: int, blur: float = 0.0) -> skia.Paint:
    p = skia.Paint(AntiAlias=True, Color=color)
    if blur:
        p.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, blur))
    return p


def stroke(color: int, width: float, blur: float = 0.0) -> skia.Paint:
    p = fill(color, blur)
    p.setStyle(skia.Paint.kStroke_Style)
    p.setStrokeWidth(width)
    p.setStrokeCap(skia.Paint.kRound_Cap)
    p.setStrokeJoin(skia.Paint.kRound_Join)
    return p


def vgrad(y0, y1, colors, stops=None, alpha=1.0) -> skia.Paint:
    shader = skia.GradientShader.MakeLinear(
        points=[(0, y0), (0, y1)], colors=[rgb(c, alpha) for c in colors], positions=stops)
    return skia.Paint(AntiAlias=True, Shader=shader)


def glow(canvas, x, y, r, color, alpha):
    shader = skia.GradientShader.MakeRadial((x, y), r, [rgb(color, alpha), rgb(color, 0.0)])
    canvas.drawCircle(x, y, r, skia.Paint(AntiAlias=True, Shader=shader))


def poly(points, close=True) -> skia.Path:
    path = skia.Path()
    path.moveTo(*points[0])
    for p in points[1:]:
        path.lineTo(*p)
    if close:
        path.close()
    return path


def outlined(canvas, path, color: int, width: float = 5.0):
    canvas.drawPath(path, fill(color))
    canvas.drawPath(path, stroke(OUTLINE, width))


def limb(canvas, points, color: int, width: float, outline: float = 8.0):
    path = poly(points, close=False)
    canvas.drawPath(path, stroke(OUTLINE, width + outline))
    canvas.drawPath(path, stroke(color, width))
