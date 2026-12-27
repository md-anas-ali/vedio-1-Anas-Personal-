"""Code-drawn 2D parable animation (no AI pictures, no GPU): python animation/render.py out.mp4 [--lang en|bn]
Story: the bamboo's quiet years. 1080x1920, 30 fps. Every frame is drawn from the time t."""
from __future__ import annotations

import math
import os
import random
import subprocess
import sys
import tempfile
import wave
from functools import lru_cache
from pathlib import Path

import numpy as np
import skia
from PIL import Image, ImageDraw, ImageFont

W, H, FPS, DUR = 1080, 1920, 30, 34.0
GY, SEED = 1250, 440  # ground line, where the bamboo stands
INK = 0xFF191A2E
FONTS = {"en": "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
         "bn": "/usr/share/fonts/truetype/noto/NotoSansBengali-Bold.ttf"}
LANG = "en"


def clamp(v, a=0.0, b=1.0):
    return max(a, min(b, v))


def ramp(t, a, b):
    x = clamp((t - a) / (b - a))
    return x * x * (3 - 2 * x)


def lerp(a, b, k):
    return a + (b - a) * k


def rgb(c, a=1.0):
    return skia.ColorSetARGB(int(255 * clamp(a)), *c)


def fill(color, blur=0):
    p = skia.Paint(Color=color, AntiAlias=True)
    if blur:
        p.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, blur))
    return p


def line(color, width):
    return skia.Paint(Color=color, AntiAlias=True, Style=skia.Paint.kStroke_Style, StrokeWidth=width,
                      StrokeCap=skia.Paint.kRound_Cap, StrokeJoin=skia.Paint.kRound_Join)


def shaded(points, colors, pos=None):
    return skia.Paint(AntiAlias=True, Dither=True, Shader=skia.GradientShader.MakeLinear(points, colors, pos))


def poly(pts, close=False):
    path = skia.Path()
    path.moveTo(*pts[0])
    for q in pts[1:]:
        path.lineTo(*q)
    if close:
        path.close()
    return path


# ---------------------------------------------------------------- sky and weather
#            time  top              middle            horizon
SKY = [(0, (58, 62, 120), (190, 130, 170), (255, 214, 170)),
       (6, (84, 132, 200), (160, 196, 232), (240, 232, 224)),
       (13.5, (90, 128, 190), (170, 190, 220), (236, 222, 214)),
       (15.5, (22, 26, 48), (44, 52, 80), (74, 82, 108)),
       (20, (22, 26, 48), (44, 52, 80), (74, 82, 108)),
       (22.5, (70, 122, 196), (148, 198, 236), (248, 236, 214)),
       (27, (70, 122, 196), (148, 198, 236), (248, 236, 214)),
       (30, (92, 66, 140), (232, 138, 160), (255, 218, 150)),
       (DUR, (84, 62, 136), (226, 128, 150), (255, 210, 140))]


def sky_at(t):
    for (a, *x), (b, *y) in zip(SKY, SKY[1:]):
        if t <= b:
            k = ramp(t, a, b)
            return [tuple(int(lerp(p, q, k)) for p, q in zip(c, d)) for c, d in zip(x, y)]
    return list(SKY[-1][1:])


def storm(t):
    return ramp(t, 13.8, 15.5) * (1 - ramp(t, 20, 22))


def years_night(t):
    """Quick days and nights while the years pass."""
    if not 7 < t < 13.6:
        return 0.0
    return max(0.0, math.sin((t - 7) / 6.6 * 4 * 2 * math.pi - math.pi / 2)) * ramp(t, 7, 7.4) * (1 - ramp(t, 13.2, 13.6))


def wind(t):
    return 0.25 + 1.6 * storm(t)


rnd = random.Random(7)
STARS = [(rnd.uniform(0, W), rnd.uniform(0, 800), rnd.uniform(1, 3), rnd.random() * 6) for _ in range(90)]
CLOUDS = [(rnd.uniform(0, W), rnd.uniform(90, 560), rnd.uniform(60, 130), rnd.uniform(8, 22)) for _ in range(7)]
RAIN = [(rnd.uniform(-200, W + 400), rnd.uniform(0, GY), rnd.uniform(30, 70), rnd.uniform(1500, 2100)) for _ in range(260)]
LEAVES = [(rnd.uniform(0, W), rnd.uniform(200, 1150), rnd.uniform(90, 260), rnd.random() * 6) for _ in range(40)]


def draw_sky(c, t):
    top, mid, low = sky_at(t)
    c.drawRect(skia.Rect.MakeLTRB(-300, -300, W + 300, GY + 40),
               shaded([(0, 0), (0, GY)], [rgb(top), rgb(mid), rgb(low)], [0, .58, 1]))
    night, st = years_night(t), storm(t)
    if night:
        c.drawRect(skia.Rect.MakeLTRB(-300, -300, W + 300, GY + 40), fill(rgb((14, 18, 46), .78 * night)))
    for x, y, r, ph in STARS:
        a = max(night, 1 - ramp(t, 0, 3)) * (.55 + .45 * math.sin(t * 3 + ph))
        if a > .03:
            c.drawCircle(x, y, r, fill(rgb((255, 255, 240), a)))
    sun = (1 - st) * (1 - night)
    sx, sy = lerp(860, 800, ramp(t, 0, 6)), lerp(1120, 520, ramp(t, 0, 7))
    if t > 27:
        sy = lerp(520, 940, ramp(t, 27, DUR))
    c.drawCircle(sx, sy, 190, fill(rgb((255, 232, 190), .45 * sun), 90))
    c.drawCircle(sx, sy, 74, fill(rgb((255, 246, 222), .95 * sun), 3))
    for i, (x, y, r, v) in enumerate(CLOUDS):
        x = (x + v * t * (1 + 3 * st)) % (W + 500) - 250
        col = (255, 255, 255) if st < .5 else (70, 78, 108)
        for dx, dy, k in ((-r, 12, .7), (0, -10, 1.0), (r, 8, .78)):
            c.drawOval(skia.Rect.MakeXYWH(x + dx - r * k, y + dy - r * k * .42, 2 * r * k, r * k * .84),
                       fill(rgb(col, (.34 + .4 * st) * (1 - .6 * night)), 14))
    if st:
        for i in range(12):
            c.drawCircle(i * 105 - 40 + 25 * math.sin(t * .7 + i), 60 + 40 * (i % 3), 135, fill(rgb((38, 42, 66), .95 * st), 8))
    for base, amp, col, off in ((GY - 110, 70, (96, 100, 150), 0), (GY - 40, 44, (62, 70, 112), 2.3)):
        pts = [(x, base - amp * math.sin(x / 190 + off) - amp * .5 * math.sin(x / 77 + off * 2)) for x in range(-300, W + 340, 40)]
        mixed = tuple(int(lerp(lerp(a, b, .3), 30, max(night, st) * .65)) for a, b in zip(col, low))
        c.drawPath(poly(pts + [(W + 300, GY + 40), (-300, GY + 40)], True), fill(rgb(mixed)))


def flash(t):
    return max((math.exp(-(t - s) * 9) for s in (15.9, 17.7, 19.1) if t >= s), default=0.0)


def draw_weather(c, t):
    st = storm(t)
    if st:
        for x, y, ln, v in RAIN:
            yy = (y + v * t) % (GY + 60)
            xx = (x - .34 * v * t) % (W + 600) - 200
            c.drawLine(xx, yy, xx - ln * .34, yy + ln, line(rgb((190, 208, 250), .5 * st), 3))
        for i in range(16):
            x = (i * 331 - t * 900) % (W + 700) - 250
            y = 240 + (i * 137) % 900
            p = skia.Path()
            p.moveTo(x + 170, y)
            p.cubicTo(x + 90, y - 8, x + 40, y + 10, x, y)
            c.drawPath(p, line(rgb((220, 230, 255), .28 * st), 3))
    for x, y, v, ph in LEAVES:
        a = max(st, .45 * ramp(t, 27, 29))
        if a:
            xx = (x - v * t * (1 + 3 * st)) % (W + 200) - 100
            yy = y + 40 * math.sin(t * 3 + ph)
            c.save()
            c.translate(xx, yy)
            c.rotate((t * 220 + ph * 60) % 360)
            c.drawOval(skia.Rect.MakeXYWH(-13, -6, 26, 12), fill(rgb((110, 190, 120), a)))
            c.restore()
    f = flash(t)
    if f > .05:
        for s in (15.9, 17.7, 19.1):
            if 0 <= t - s < .22:
                r = random.Random(int(s * 10))
                x = r.uniform(700, 950)
                pts = [(x, 100)]
                for i in range(1, 9):
                    pts.append((pts[-1][0] + r.uniform(-60, 40), 100 + i * 105))
                c.drawPath(poly(pts), line(rgb((180, 200, 255), .5), 18))
                c.drawPath(poly(pts), line(rgb((255, 255, 255)), 5))
        c.drawRect(skia.Rect.MakeLTRB(-300, -300, W + 300, H + 300), fill(rgb((220, 228, 255), .45 * f)))


# ---------------------------------------------------------------- ground and roots
ROCKS = [(rnd.uniform(-60, W + 60), rnd.uniform(GY + 90, H + 60), rnd.uniform(14, 70) * (1 if i % 3 else .5),
          rnd.random()) for i in range(44)]


def draw_ground(c, t):
    c.drawRect(skia.Rect.MakeLTRB(-300, GY, W + 300, H + 300),
               shaded([(0, GY), (0, H)], [rgb((100, 70, 70)), rgb((34, 26, 40))]))
    for k, col in ((150, (84, 58, 66)), (330, (66, 46, 58)), (500, (50, 36, 50))):
        pts = [(x, GY + k + 22 * math.sin(x / 130 + k)) for x in range(-300, W + 340, 45)]
        c.drawPath(poly(pts + [(W + 300, H + 300), (-300, H + 300)], True), fill(rgb(col)))
    for x, y, r, v in ROCKS:
        oval = skia.Rect.MakeXYWH(x - r, y - r * .7, 2 * r, 1.4 * r)
        c.drawOval(oval, shaded([(x, y - r), (x, y + r)], [rgb((96, 88, 130)), rgb((52, 46, 78))]))
        c.drawOval(oval, line(INK, 4))
    grass = skia.Path()
    grass.moveTo(-300, GY + 34)
    for x in range(-300, W + 330, 30):
        grass.lineTo(x, GY - 4 + 5 * math.sin(x * .07))
    grass.lineTo(W + 300, GY + 34)
    for x in range(W + 300, -330, -30):
        grass.lineTo(x, GY + 28 + 9 * math.sin(x * .11))
    grass.close()
    c.drawPath(grass, shaded([(0, GY), (0, GY + 34)], [rgb((96, 170, 106)), rgb((40, 96, 82))]))
    c.drawPath(grass, line(INK, 5))
    for i in range(60):
        x = -40 + i * 20 + 9 * math.sin(i * 7)
        lean = 10 * wind(t) * math.sin(t * 4 + i)
        c.drawLine(x, GY, x - lean, GY - 14 - (i * 5) % 12, line(rgb((86, 154, 96)), 4))


def make_roots():
    r, out = random.Random(11), []  # (start time, points, width at base)

    def grow(x, y, ang, length, width, start, depth):
        pts = [(x, y)]
        for _ in range(9):
            ang += r.uniform(-.32, .32) + (math.pi / 2 - ang) * .07
            x, y = x + math.cos(ang) * length / 9, y + math.sin(ang) * length / 9
            pts.append((x, y))
        out.append((start, pts, width))
        if depth:
            for i in (3, 6):
                grow(*pts[i], ang + r.choice((-1, 1)) * r.uniform(.7, 1.2), length * .52, width * .5, start + i * .6, depth - 1)

    for i, (ang, length) in enumerate(((.25, 430), (.85, 500), (1.5, 600), (2.2, 520), (2.9, 440))):
        grow(SEED, GY + 8, ang, length, 30 - 2 * abs(i - 2), 5.5 + i * .55, 2)
    return out


ROOTS = make_roots()


def draw_roots(c, t):
    for colour, extra in ((INK, 9), (rgb((196, 150, 116)), 0), (rgb((232, 196, 160), .6), -1)):
        for start, pts, width in ROOTS:
            g = clamp((t - start) / 5.2) * 9
            for i in range(math.ceil(g)):
                (x0, y0), (x1, y1) = pts[i], pts[i + 1]
                k = min(1.0, g - i)
                w = width * (1 - i / 11) * (.55 + .45 * ramp(t, 8, 22))
                stroke = w * .28 if extra < 0 else w + extra
                c.drawLine(x0, y0, lerp(x0, x1, k), lerp(y0, y1, k), line(colour, stroke))


# ---------------------------------------------------------------- plants
def leaf(c, x, y, ang, size, shade):
    c.save()
    c.translate(x, y)
    c.rotate(ang)
    p = skia.Path()
    p.moveTo(0, 0)
    p.quadTo(size * .45, -size * .24, size, 0)
    p.quadTo(size * .45, size * .24, 0, 0)
    c.drawPath(p, shaded([(0, -size * .2), (0, size * .2)],
                         [rgb((150 + shade, 214, 122)), rgb((46 + shade, 128, 96))]))
    c.drawPath(p, line(INK, 2.6))
    c.restore()


def bamboo(c, t, x, height, width, seed):
    if height < 30:
        return
    r = random.Random(seed)
    n = max(1, math.ceil(height / 108))
    sway = lambda h: (h / 1000) ** 2 * (34 * math.sin(t * 1.7 + seed) * (1 + wind(t)) - 90 * storm(t))
    for i in range(n):
        a, b = i * height / n, (i + 1) * height / n
        x0, x1, y0, y1 = x + sway(a), x + sway(b), GY - a, GY - b
        w = width * (1 - .35 * i / 10)
        seg = poly([(x0 - w / 2, y0), (x1 - w * .46, y1), (x1 + w * .46, y1), (x0 + w / 2, y0)], True)
        c.drawPath(seg, shaded([(x0 - w / 2, 0), (x0 + w / 2, 0)],
                               [rgb((76, 140, 70)), rgb((174, 214, 108)), rgb((66, 122, 68))], [0, .36, 1]))
        c.drawPath(seg, line(INK, 4))
        c.drawRoundRect(skia.Rect.MakeXYWH(x1 - w * .62, y1 - 6, w * 1.24, 12), 6, 6, fill(rgb((208, 226, 130))))
        c.drawRoundRect(skia.Rect.MakeXYWH(x1 - w * .62, y1 - 6, w * 1.24, 12), 6, 6, line(INK, 3.5))
    for i in range(2, n + 1):
        h = i * height / n
        bx, by = x + sway(h), GY - h
        side = 1 if i % 2 else -1
        if h > 260 or i == n:
            tx, ty = bx + side * 70, by - 34
            c.drawLine(bx, by, tx, ty, line(INK, 9))
            c.drawLine(bx, by, tx, ty, line(rgb((100, 160, 80)), 4))
            for k in range(6):
                ang = (0 if side > 0 else 180) + r.uniform(-60, 75) * side + 7 * math.sin(t * 3 + k + i) * (1 + wind(t))
                leaf(c, tx, ty, ang, r.uniform(58, 96), r.randint(-20, 20))


def draw_plants(c, t):
    sprout = ramp(t, 8.5, 12)
    grow = ramp(t, 22.3, 27.2)
    if grow < .02:
        for k, ang in enumerate((-150, -30)):
            if sprout:
                c.drawLine(SEED, GY, SEED, GY - 40 * sprout, line(INK, 10))
                c.drawLine(SEED, GY, SEED, GY - 40 * sprout, line(rgb((132, 196, 96)), 5))
                leaf(c, SEED, GY - 40 * sprout, ang + 8 * math.sin(t * 4 + k) * (1 + wind(t)), 42 * sprout, 0)
    else:
        bamboo(c, t, SEED, 40 + 770 * grow, 30 + 24 * grow, 3)
    bamboo(c, t, SEED - 190, 660 * ramp(t, 24.5, 29.5), 38, 5)
    bamboo(c, t, SEED - 100, 470 * ramp(t, 26, 30.5), 32, 9)


# ---------------------------------------------------------------- the man
# time: hip x, hip y (above ground), lean, hand near, hand far, foot near, foot far, head tilt
def P(t, x, hip, lean, h1, h2, f1=(-28, 0), f2=(34, 0), tilt=0):
    return t, (x, hip, lean, *h1, *h2, *f1, *f2, tilt)


STAND = lambda t, x: P(t, x, 162, 0, (-30, 140), (30, 140))
KNEEL = lambda t, x, h1, h2: P(t, x, 92, -38, h1, h2, (-20, 0), (100, 6), -8)
POUR = lambda t, x, dip: P(t, x, 140, -18 - dip, (-112, 190 - dip), (-60, 178 - dip))
HUDDLE = lambda t, x: P(t, x, 40, -30, (-74, 82), (-52, 70), (-96, 0), (-62, 0), -26)
POSES = [
    STAND(0, 900), STAND(.8, 800), KNEEL(1.8, 660, (-150, 80), (-120, 60)), KNEEL(2.6, 620, (-176, 8), (-140, 40)),
    KNEEL(3.6, 620, (-168, 4), (-150, 6)), KNEEL(4.2, 620, (-180, 20), (-130, 4)), STAND(5.2, 640),
    POUR(6.2, 620, 0), POUR(7.2, 620, 14), POUR(8.2, 620, 0), POUR(9.4, 620, 16), POUR(10.6, 620, 2),
    POUR(11.8, 620, 16), POUR(13.0, 620, 4), STAND(14.2, 640),
    P(15.4, 660, 140, -8, (-44, 290), (10, 180), tilt=-6), HUDDLE(16.8, 690), HUDDLE(21.6, 690),
    STAND(22.8, 700), P(23.8, 760, 150, 10, (-36, 150), (40, 150), tilt=14),
    P(25.2, 800, 150, 14, (-80, 330), (60, 310), (-44, 0), (44, 0), 26),
    P(26.8, 800, 150, 14, (-64, 350), (44, 330), (-44, 0), (44, 0), 28),
    STAND(28.4, 720), P(30.2, 650, 40, 16, (-58, 70), (44, 40), (-130, 0), (-86, 0), 14),
    P(DUR, 650, 40, 18, (-58, 72), (44, 40), (-130, 0), (-86, 0), 22)]


def pose(t):
    for (a, x), (b, y) in zip(POSES, POSES[1:]):
        if t <= b:
            k = ramp(t, a, b)
            out = [lerp(p, q, k) for p, q in zip(x, y)]
            if abs(y[0] - x[0]) > 25 and y[1] > 135 and x[1] > 135:  # walking: lift the feet in turn
                s = math.sin((t - a) * 2.6 * math.pi)
                out[8] += 34 * max(0, s)
                out[10] += 34 * max(0, -s)
            return out
    return list(POSES[-1][1])


def joint(a, b, l1, l2, bend):
    """Two-bone limb from a towards b: returns (elbow or knee, end)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    d = clamp(math.hypot(dx, dy), abs(l1 - l2) + 1, l1 + l2 - .5)
    base = math.atan2(dy, dx)
    inner = math.acos(clamp((l1 * l1 + d * d - l2 * l2) / (2 * l1 * d), -1, 1))
    mid = (a[0] + l1 * math.cos(base + bend * inner), a[1] + l1 * math.sin(base + bend * inner))
    return mid, (a[0] + d * math.cos(base), a[1] + d * math.sin(base))


def limb(c, pts, width, tone):
    c.drawPath(poly(pts), line(INK, width + 10))
    c.drawPath(poly(pts), line(tone, width))
    for x, y in pts[1:]:
        c.drawCircle(x, y, width * .34, line(rgb((140, 146, 190), .7), 2.5))


def can(c, x, y, tip):
    c.save()
    c.translate(x, y)
    c.rotate(-tip)
    body = skia.Rect.MakeXYWH(-52, -6, 70, 56)
    spout = poly([(-50, 16), (-104, -10), (-96, -22), (-50, -2)], True)
    for shape in (spout,):
        c.drawPath(shape, fill(rgb((218, 160, 82))))
        c.drawPath(shape, line(INK, 4.5))
    c.drawRoundRect(body, 10, 10, shaded([(-52, 0), (18, 0)], [rgb((246, 196, 108)), rgb((180, 118, 62))]))
    c.drawRoundRect(body, 10, 10, line(INK, 4.5))
    c.drawArc(skia.Rect.MakeXYWH(-40, -40, 50, 60), 190, 160, False, line(INK, 8))
    c.restore()


def draw_man(c, t):
    x, hip, lean, h1x, h1y, h2x, h2y, f1x, f1y, f2x, f2y, tilt = pose(t)
    breathe = 3 * math.sin(t * 2.6)
    pelvis = (x, GY - hip)
    a = math.radians(lean)
    neck = (x + math.sin(a) * 124, pelvis[1] - math.cos(a) * 124 + breathe)
    ha = math.radians(lean * .5 + tilt)
    head = (neck[0] + math.sin(ha) * 46, neck[1] - math.cos(ha) * 46)
    shoulder = (lerp(pelvis[0], neck[0], .86), lerp(pelvis[1], neck[1], .86))
    far, near = rgb((184, 188, 224)), rgb((242, 243, 255))
    c.drawOval(skia.Rect.MakeXYWH(x - 110, GY - 10, 220, 22), fill(rgb((10, 20, 20), .3), 8))
    for hx, hy, fx, fy, tone, part in ((h2x, h2y, f2x, f2y, far, "back"), (h1x, h1y, f1x, f1y, near, "front")):
        knee, foot = joint(pelvis, (x + fx, GY - fy - 9), 84, 84, 1)
        limb(c, [pelvis, knee, foot], 18, tone)
        limb(c, [foot, (foot[0] - 26, foot[1] + 2)], 15, tone)
        if part == "front":
            limb(c, [pelvis, neck], 24, near)
        elbow, hand = joint(shoulder, (x + hx, GY - hy), 70, 70, -1)
        limb(c, [shoulder, elbow, hand], 16, tone)
        c.drawCircle(hand[0], hand[1], 11, fill(tone))
        c.drawCircle(hand[0], hand[1], 11, line(INK, 4))
    c.drawCircle(head[0], head[1], 44, skia.Paint(AntiAlias=True, Shader=skia.GradientShader.MakeRadial(
        (head[0] - 14, head[1] - 16), 80, [rgb((255, 255, 255)), rgb((184, 188, 228))])))
    c.drawCircle(head[0], head[1], 44, line(INK, 6))
    if 5.6 < t < 13.6:
        _, hand = joint(shoulder, (x + h1x, GY - h1y), 70, 70, -1)
        tip = ramp(t, 6, 6.6) * (1 - ramp(t, 13, 13.6)) * 24
        can(c, hand[0] - 6, hand[1], tip)
        if tip > 15:
            sx, sy = hand[0] - 100, hand[1] + 20
            for i in range(14):
                k = (t * 1.7 + i / 14) % 1
                dx, dy = sx - 62 * k, sy + (GY - sy) * k * k
                c.drawOval(skia.Rect.MakeXYWH(dx - 4, dy - 8, 8, 16), fill(rgb((160, 214, 255), .9)))


def draw_seed(c, t):
    if 2.2 < t < 3.6:
        k = ramp(t, 2.6, 3.5)
        x, y = lerp(448, SEED, k), lerp(GY - 40, GY + 8, k)
        c.drawOval(skia.Rect.MakeXYWH(x - 11, y - 14, 22, 28), fill(rgb((250, 206, 110))))
        c.drawOval(skia.Rect.MakeXYWH(x - 11, y - 14, 22, 28), line(INK, 4))
    elif t >= 3.6:
        c.drawCircle(SEED, GY + 9, 30, fill(rgb((255, 220, 140), .28 * (1 - ramp(t, 8, 10))), 14))
        c.drawOval(skia.Rect.MakeXYWH(SEED - 10, GY + 2, 20, 16), fill(rgb((250, 206, 110))))


# ---------------------------------------------------------------- words
# start, end, y, size, words in each language
TEXTS = [
    (.6, 5.6, 160, 88, {"en": "A tiny seed", "bn": "একটি ছোট বীজ"}),
    (7.0, 8.6, 160, 92, {"en": "YEAR 1", "bn": "বছর ১"}),
    (8.7, 10.2, 160, 92, {"en": "YEAR 2", "bn": "বছর ২"}),
    (10.3, 11.8, 160, 92, {"en": "YEAR 3", "bn": "বছর ৩"}),
    (11.9, 13.8, 160, 92, {"en": "YEAR 4", "bn": "বছর ৪"}),
    (15.6, 19.0, 160, 80, {"en": "Is nothing happening?", "bn": "কিছুই কি হচ্ছে না?"}),
    (19.3, 21.8, 160, 80, {"en": "Still, he stayed.", "bn": "তবু সে ছাড়ল না।"}),
    (23.0, 27.6, 160, 104, {"en": "YEAR 5", "bn": "বছর ৫"}),
    (29.3, DUR, 160, 96, {"en": "Roots first,", "bn": "আগে শেকড়,"}),
    (30.6, DUR, 290, 96, {"en": "then height.", "bn": "তারপর উচ্চতা।"})]


@lru_cache(maxsize=None)
def words(text, size, lang):
    font = ImageFont.truetype(FONTS[lang], size, layout_engine=ImageFont.Layout.RAQM)
    pad = 30
    l, t, r, b = ImageDraw.Draw(Image.new("L", (1, 1))).textbbox((0, 0), text, font=font, stroke_width=7)
    img = Image.new("RGBA", (r - l + 2 * pad, b - t + 2 * pad))
    ImageDraw.Draw(img).text((pad - l, pad - t), text, font=font, fill="white", stroke_width=7, stroke_fill="#191a2e")
    arr = np.asarray(img).copy()
    return skia.Image.fromarray(arr, colorType=skia.kRGBA_8888_ColorType, alphaType=skia.kUnpremul_AlphaType)


def draw_words(c, t):
    for start, end, y, size, text in TEXTS:
        if start <= t <= end:
            a = ramp(t, start, start + .35) * (1 if end == DUR else 1 - ramp(t, end - .3, end))
            img = words(text[LANG], size, LANG)
            p = skia.Paint(Color=rgb((255, 255, 255), a))
            c.drawImage(img, (W - img.width()) / 2, y + 26 * (1 - ramp(t, start, start + .5)), skia.SamplingOptions(), p)


# ---------------------------------------------------------------- frame, camera, sound
CAMERA = [(0, 1.16, 520, 1180), (5.5, 1.22, 500, 1200), (7, 1.0, 540, 1100), (13, 1.04, 520, 1180),
          (15, 1.0, 540, 960), (17.5, 1.18, 620, 1100), (21, 1.22, 620, 1110), (23, 1.1, 540, 1100),
          (27, 1.0, 540, 960), (DUR, 1.07, 520, 960)]


def frame(c, t):
    for (a, *x), (b, *y) in zip(CAMERA, CAMERA[1:]):
        if t <= b:
            z, fx, fy = (lerp(p, q, ramp(t, a, b)) for p, q in zip(x, y))
            break
    c.save()
    # keep the view inside the drawn world
    fx, fy = clamp(fx, W / 2 / z, W - W / 2 / z), clamp(fy, H / 2 / z, H - H / 2 / z)
    shake = 6 * flash(t)
    c.translate(W / 2 + shake * math.sin(t * 90), H / 2 + shake * math.cos(t * 77))
    c.scale(z, z)
    c.translate(-fx, -fy)
    draw_sky(c, t)
    draw_ground(c, t)
    draw_roots(c, t)
    draw_seed(c, t)
    draw_plants(c, t)
    draw_man(c, t)
    draw_weather(c, t)
    dark = max(.35 * storm(t), .3 * years_night(t))
    if dark:
        c.drawRect(skia.Rect.MakeLTRB(-300, -300, W + 300, H + 300), fill(rgb((10, 12, 34), dark)))
    c.restore()
    c.drawRect(skia.Rect.MakeWH(W, H), skia.Paint(Shader=skia.GradientShader.MakeRadial(
        (W / 2, H * .46), H * .68, [0x00000000, 0x00000000, 0x66000008], [0, .62, 1])))
    draw_words(c, t)
    edge = max(1 - ramp(t, 0, .7), ramp(t, DUR - .6, DUR))
    if edge:
        c.drawRect(skia.Rect.MakeWH(W, H), fill(rgb((0, 0, 0), edge)))


def soundtrack(path: Path, rate=44100):
    """Wind, rain, thunder, water drops and a soft pad, all synthesised (nothing to license)."""
    n = int(DUR * rate)
    t = np.arange(n) / rate
    rng = np.random.default_rng(3)
    env = np.vectorize(storm)(t[::441]).repeat(441)[:n]

    def smooth(x, k):
        return np.convolve(x, np.ones(k) / k, mode="same")

    noise = rng.standard_normal(n)
    out = smooth(noise, 120) * (.12 + .5 * env) * (1 + .5 * np.sin(2 * np.pi * .23 * t))
    out += (noise - smooth(noise, 6)) * .05 * env
    chords = [(0, (220, 277.2, 329.6)), (6.5, (196, 246.9, 293.7)), (14.5, (174.6, 207.7, 261.6)),
              (22.3, (261.6, 329.6, 392)), (28.5, (220, 277.2, 329.6, 440))]
    for i, (start, notes) in enumerate(chords):
        end = chords[i + 1][0] if i + 1 < len(chords) else DUR
        gate = np.clip((t - start) / 1.2, 0, 1) * np.clip((end + .8 - t) / 1.2, 0, 1)
        out += gate * .045 * sum(np.sin(2 * np.pi * f * t) + .25 * np.sin(4 * np.pi * f * t) for f in notes)

    def hit(at, freq, decay, gain):
        m = (t >= at) & (t < at + 6 / decay)
        u = t[m] - at
        out[m] += gain * np.sin(2 * np.pi * freq * u * (1 + .6 * np.exp(-u * 30))) * np.exp(-u * decay)

    for at in np.arange(6.4, 13.2, .42):
        hit(at, 900 + 350 * rng.random(), 26, .08)
    for k, f in enumerate((523, 587, 659, 784, 880, 1047, 1175, 1319)):
        hit(22.4 + k * .55, f, 4, .12)
    hit(3.5, 180, 9, .35)
    for at in (16.0, 17.85, 19.25):
        m = (t >= at) & (t < at + 2.2)
        rumble = smooth(rng.standard_normal(m.sum()), 500)
        out[m] += rumble * np.exp(-(t[m] - at) * 1.8) * 9
    out *= np.clip(t / .8, 0, 1) * np.clip((DUR - t) / 1.2, 0, 1)
    out = (out / np.abs(out).max() * .8 * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(out.tobytes())


def main():
    global LANG
    args = sys.argv[1:]
    LANG = os.getenv("VIDEO_LANG") or "en"
    if "--lang" in args:
        i = args.index("--lang")
        LANG = args[i + 1]
        del args[i:i + 2]
    if LANG not in FONTS:
        raise SystemExit("language must be en or bn")
    out = Path(args[0] if args else "animation.mp4")
    out.parent.mkdir(parents=True, exist_ok=True)
    surface = skia.Surface(W, H)
    if len(args) > 1:  # still pictures for checking: render.py dir/x.mp4 3 12 24
        for s in args[1:]:
            with surface as c:
                frame(c, float(s))
            surface.makeImageSnapshot().save(str(out.parent / f"still_{s}.png"), skia.kPNG)
        return
    with tempfile.TemporaryDirectory() as tmp:
        sound = Path(tmp) / "sound.wav"
        soundtrack(sound)
        ff = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}",
                               "-r", str(FPS), "-i", "-", "-i", str(sound), "-c:v", "libx264", "-preset", "slow",
                               "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest",
                               "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
        for i in range(int(DUR * FPS)):
            with surface as c:
                frame(c, i / FPS)
            ff.stdin.write(surface.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType).tobytes())
        ff.stdin.close()
        if ff.wait():
            raise SystemExit("ffmpeg failed")
    print(out)


if __name__ == "__main__":
    main()
