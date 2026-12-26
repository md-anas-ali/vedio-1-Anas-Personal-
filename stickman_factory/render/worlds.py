"""Story worlds. A single progress value p (0..1) drives both the set and the hero, so the story is visible."""
from __future__ import annotations

import math
import skia

from . import nature
from .draw import (ltrb, OUTLINE, fill, glow, lerp, limb, mix, noise, outlined, poly, rgb, smooth, stroke, vgrad)

SOIL = (74, 52, 66)
DEEP = (30, 22, 40)
GRASS = (78, 150, 112)
ROCK = (96, 86, 122)


def clamp01(v):
    return max(0.0, min(1.0, v))


def terrain(canvas, surface, seed, grass=GRASS, soil=SOIL, deep=DEEP, rocks=130):
    """Cross-section ground under a surface polyline."""
    if surface[0][0] <= -700:
        surface = [(-2400, surface[0][1])] + surface
    if surface[-1][0] >= 700:
        surface = surface + [(2600, surface[-1][1])]
    path = poly(surface + [(surface[-1][0], 1900), (surface[0][0], 1900)])
    top = min(y for _, y in surface)
    canvas.drawPath(path, vgrad(top, 900, [soil, mix(soil, deep, 0.6), deep], [0.0, 0.4, 1.0]))
    canvas.save()
    canvas.clipPath(path, doAntiAlias=True)
    x0, x1 = surface[0][0], surface[-1][0]
    if nature.ENABLED:
        for k, depth in enumerate((150, 330, 560)):
            band = [(x, y + depth + math.sin(x * .006 + seed + k) * 30) for x in range(int(x0), int(x1) + 80, 80) for y in [top]]
            canvas.drawPath(poly(band, close=False), stroke(rgb(mix(soil, (170, 130, 150), .5), .20), 34 - k * 6, 5))
        canvas.drawPaint(skia.Paint(Shader=nature.grain()))
    for i in range(rocks):
        x, y = lerp(x0, x1, noise(seed + i)), top + 50 + noise(seed + i * 3.1) * (850 - top)
        rx = 14 + noise(seed + i * 7) * 46
        if nature.ENABLED:
            nature.rock(canvas, x, y, rx, seed + i, mix(soil, (112, 98, 148), 0.5))
        else:
            canvas.drawOval(ltrb(x - rx, y - rx * 0.66, x + rx, y + rx * 0.66), fill(rgb(mix(soil, (130, 120, 175), 0.35), 0.45)))
    edge = poly(surface, close=False)
    canvas.drawPath(edge, stroke(rgb(mix(soil, (0, 0, 0), 0.35), 0.8), 60))
    canvas.restore()
    canvas.drawPath(path, stroke(OUTLINE, 6))
    canvas.drawPath(edge, stroke(OUTLINE, 26))
    canvas.drawPath(edge, stroke(rgb(grass), 17))


def tufts(canvas, surface, seed, t, wind, color=GRASS):
    for (ax, ay), (bx, by) in zip(surface, surface[1:]):
        n = int(math.hypot(bx - ax, by - ay) / 55)
        for i in range(n):
            k = (i + noise(seed + i + ax)) / n
            x, y = lerp(ax, bx, k), lerp(ay, by, k) - 6
            sway = math.sin(t * 2.4 + x * 0.03) * (3 + wind * 12) + wind * 8
            for d in (-9, 0, 9):
                canvas.drawLine(x, y, x + d + sway, y - 17 - noise(x + d) * 14, stroke(rgb(color), 4))


def rays(canvas, x, y, t, amount, color=(255, 232, 170)):
    if amount <= 0:
        return
    glow(canvas, x, y, 560, color, 0.55 * amount)
    for i in range(12):
        a = i * math.tau / 12 + t * 0.12
        canvas.drawPath(poly([(x, y), (x + math.cos(a - 0.06) * 900, y + math.sin(a - 0.06) * 900),
                              (x + math.cos(a + 0.06) * 900, y + math.sin(a + 0.06) * 900)]),
                        fill(rgb(color, 0.11 * amount), 8))


def flag(canvas, x, y, t, color):
    limb(canvas, [(x, y), (x, y - 250)], rgb((214, 190, 150)), 9, 6)
    wave = [(x + i * 22, y - 250 + math.sin(t * 6 - i * 0.8) * i * 2.4) for i in range(7)]
    low = [(px, py + 82 - i * 6) for i, (px, py) in enumerate(wave)]
    outlined(canvas, poly(wave + low[::-1]), rgb(color), 4)


def grove(canvas, spots, seed, p, t, ctx):
    """spots: (x, ground y, scale). Snow worlds use the teal set."""
    if not nature.ENABLED:
        return
    for i, (x, y, scale) in enumerate(spots):
        kind = 1 if ctx["snow"] else (seed + i) % 3
        nature.tree(canvas, x, y, seed + i * 11, clamp01(p) * .85 + .15 * i, t, ctx["wind"], kind, scale * 1.3)


class World:
    name = ""
    actions = {}  # role -> action
    start_x = 0.0

    def __init__(self, seed: int, accent):
        self.seed, self.accent = seed, accent

    def hero(self, p, action, t):
        return (lerp(-300, 300, p), 0.0, 1)

    def adjust_pose(self, pose, action):
        return pose

    def back(self, canvas, p, t, ctx):
        raise NotImplementedError

    def front(self, canvas, p, t, ctx):
        pass

    def interest(self, p):
        """World point worth showing next to the hero."""
        x, y, _ = self.hero(p, "idle", 0)
        return (x + 160, y - 180)


class Climb(World):
    name = "climb"
    actions = dict(intro="walk", work="climb", fail="fall", despair="despair", insight="think",
                   push="climb", triumph="celebrate")
    path = [(-720, 0), (-240, 0), (-150, -160), (-40, -190), (40, -390), (150, -420),
            (230, -640), (340, -670), (420, -900), (760, -900)]
    way = [(-300, 0), (-200, -40), (-95, -175), (0, -285), (95, -405), (190, -530), (285, -655), (375, -780), (520, -900)]

    def _at(self, p):
        if p < 0:
            return (-300 + p * 1500, 0.0)
        f = clamp01(p) * (len(self.way) - 1)
        i = min(int(f), len(self.way) - 2)
        (ax, ay), (bx, by) = self.way[i], self.way[i + 1]
        return (lerp(ax, bx, f - i), lerp(ay, by, f - i))

    def hero(self, p, action, t):
        x, y = self._at(p)
        return (x, y, 1)

    def back(self, canvas, p, t, ctx):
        rays(canvas, 560, -1060, t, ctx["glory"])
        terrain(canvas, self.path, self.seed, grass=mix(GRASS, (230, 240, 255), ctx["snow"]), soil=(82, 68, 100))
        tufts(canvas, self.path[:2], self.seed, t, ctx["wind"])
        grove(canvas, [(-560, 0, 1.0), (700, -900, .85)], self.seed, p, t, ctx)
        for x, y in self.path[2::2]:
            for i in range(3):
                canvas.drawLine(x + 8, y + 40 + i * 44, x + 64, y + 30 + i * 46, stroke(rgb((28, 18, 40), 0.55), 7))
        flag(canvas, 620, -900, t, self.accent)

    def front(self, canvas, p, t, ctx):
        if ctx["action"] == "fall":
            x, y = self._at(p)
            for i in range(9):
                lt = (ctx["local"] * 1.1 + noise(i) * 0.7) % 1.4
                rx, ry = x - 80 + noise(i * 3) * 220 - lt * 90, y - 420 + lt * lt * 420
                outlined(canvas, poly([(rx - 22, ry), (rx - 4, ry - 24), (rx + 22, ry - 8), (rx + 12, ry + 18)]), rgb(ROCK), 4)


class Boulder(World):
    name = "boulder"
    actions = dict(intro="walk", work="push", fail="fall", despair="despair", insight="think",
                   push="push", triumph="celebrate")
    path = [(-760, 20), (-330, 0), (470, -470), (900, -470)]
    R = 128

    def _ground(self, x):
        if x < -330:
            return 0.0
        return -470 * clamp01((x + 330) / 800)

    def hero(self, p, action, t):
        x = -320 + p * 720
        return (x, self._ground(x) - 4, 1)

    def _rock(self, p, t, ctx):
        if ctx["action"] in ("despair", "think", "fall"):
            gap = 270 if ctx["action"] != "fall" else 215
        elif ctx["action"] == "celebrate":
            gap = 330
        else:
            gap = 205
        x = -320 + p * 720 + gap
        if ctx["role"] == "intro":
            x = -110
        return x, self._ground(x) - self.R + 4

    def back(self, canvas, p, t, ctx):
        rays(canvas, 640, -650, t, ctx["glory"])
        terrain(canvas, self.path, self.seed)
        tufts(canvas, self.path, self.seed, t, ctx["wind"])
        flag(canvas, 530, -470, t, self.accent)
        grove(canvas, [(-560, 8, 1.05), (930, -470, .9)], self.seed, p, t, ctx)
        x, y = self._rock(p, t, ctx)
        ang = x / self.R
        if ctx["action"] != "push" and x < 470:  # wedge on the downhill side
            wx = x - self.R * 0.55
            outlined(canvas, poly([(wx - 60, self._ground(wx - 60)), (wx, self._ground(wx) - 52),
                                   (wx + 30, self._ground(wx + 30))]), rgb((150, 112, 84)), 6)
        pts = []
        for i in range(14):
            a = ang + i * math.tau / 14
            r = self.R * (0.9 + 0.14 * noise(self.seed + i))
            pts.append((x + math.cos(a) * r, y + math.sin(a) * r))
        glow(canvas, x, y + self.R, 190, (0, 0, 0), 0.45)
        outlined(canvas, poly(pts), rgb(ROCK), 7)
        canvas.save()
        canvas.clipPath(poly(pts), doAntiAlias=True)
        canvas.drawCircle(x - 46, y - 52, 115, fill(rgb((182, 168, 214), 0.45), 26))
        canvas.drawCircle(x + 66, y + 74, 105, fill(rgb((28, 18, 44), 0.55), 26))
        for i in range(3):
            a = ang + i * 2.1
            canvas.drawPath(poly([(x + math.cos(a) * 30, y + math.sin(a) * 30), (x + math.cos(a + .3) * 75, y + math.sin(a + .3) * 75),
                                  (x + math.cos(a + .15) * 126, y + math.sin(a + .15) * 126)], close=False), stroke(rgb((40, 28, 56), .8), 6))
        canvas.restore()


class Wall(World):
    name = "wall"
    actions = dict(intro="walk", work="hammer", fail="fall", despair="despair", insight="think",
                   push="hammer", triumph="walk")
    X = 90

    def hero(self, p, action, t):
        if p > 1.0:
            return (-90 + (p - 1.0) * 2200, 0.0, 1)
        if p < 0:
            return (-90 + p * 1800, 0.0, 1)
        return (-90 - (110 if action in ("despair", "think", "fall") else 0), 0.0, 1)

    def back(self, canvas, p, t, ctx):
        surf = [(-760, 0), (900, 0)]
        dmg = clamp01(p)
        broken = clamp01((dmg - 0.9) / 0.1)
        x0, x1, top = self.X, self.X + 190, -884
        rays(canvas, x1 - 60, -200, t, max(ctx["glory"], broken))
        terrain(canvas, surf, self.seed)
        tufts(canvas, surf, self.seed, t, ctx["wind"])
        grove(canvas, [(-520, 0, 1.05), (560, 0, 1.2)], self.seed, p, t, ctx)
        cy = -200.0
        for r in range(17):
            y = r * -52 - 48
            off = 48 if r % 2 else 0
            for c in range(-1, 3):
                bx0, bx1 = max(x0, x0 + c * 96 + off), min(x1, x0 + c * 96 + off + 92)
                if bx1 - bx0 < 8:
                    continue
                dist = math.hypot((bx0 + bx1) / 2 - x0 - 70, y + 26 - cy)
                if broken and dist < 210 * broken:
                    fx = bx0 + broken * (120 + noise(r * 5 + c) * 240)
                    fy = min(-44.0, y + broken * broken * (-y - 40))
                    canvas.save()
                    canvas.translate(fx, fy)
                    canvas.rotate(broken * 200 * (noise(r + c) - 0.5))
                    canvas.drawRect(ltrb(0, 0, bx1 - bx0, 46), fill(rgb((124, 82, 112))))
                    canvas.drawRect(ltrb(0, 0, bx1 - bx0, 46), stroke(OUTLINE, 5))
                    canvas.restore()
                    continue
                tone = mix((108, 72, 106), (160, 108, 124), noise(self.seed + r * 7 + c))
                canvas.drawRect(ltrb(bx0, y, bx1, y + 48), fill(rgb(tone)))
                canvas.drawRect(ltrb(bx0, y, bx1, y + 48), stroke(OUTLINE, 5))
                canvas.drawLine(bx0 + 6, y + 8, bx1 - 6, y + 8, stroke(rgb((255, 214, 190), 0.22), 4))
        for i in range(int(clamp01(dmg / 0.9) * 13) if not broken else 0):
            a = math.pi + (noise(self.seed + i) - 0.5) * 2.7 if i % 2 else (noise(i) - 0.5) * 2.4
            pts, x, y = [(x0 + 30, cy)], x0 + 30, cy
            for k in range(1, 3 + int(dmg * 4)):
                x = max(x0 + 4, min(x1 - 4, x + math.cos(a) * 34 + (noise(i * 9 + k) - .5) * 40))
                y += math.sin(a) * 46 + (noise(i * 4 + k) - .5) * 50
                pts.append((x, y))
            path = poly(pts, close=False)
            canvas.drawPath(path, stroke(rgb((255, 214, 140), clamp01((dmg - 0.45) * 2)), 13, 7))
            canvas.drawPath(path, stroke(OUTLINE, 6))
        outlined(canvas, poly([(x0 - 14, top - 36), (x1 + 14, top - 36), (x1 + 14, top), (x0 - 14, top)]), rgb((92, 76, 118)), 5)

    def front(self, canvas, p, t, ctx):
        if ctx["action"] == "hammer" and "hands" in ctx:
            hx, hy = ctx["hands"]["hand_r"]
            a = ctx["pose"].get("tool", 0.0)
            ex, ey = hx + math.cos(a) * 66, hy + math.sin(a) * 66
            limb(canvas, [(hx, hy), (ex, ey)], rgb((196, 150, 108)), 11, 6)
            canvas.save()
            canvas.translate(ex, ey)
            canvas.rotate(math.degrees(a))
            canvas.drawRect(ltrb(-17, -36, 17, 36), fill(rgb((170, 178, 206))))
            canvas.drawRect(ltrb(-17, -36, 17, 36), stroke(OUTLINE, 6))
            canvas.restore()
            if (ctx["local"] * 1.25) % 1.0 > 0.8:
                for i in range(12):
                    ang = math.pi + (noise(i + int(ctx["local"] * 1.25)) - .5) * 2.4
                    d = 30 + noise(i * 3) * 80
                    canvas.drawLine(self.X + math.cos(ang) * 18, ey + math.sin(ang) * 18,
                                    self.X + math.cos(ang) * d, ey + math.sin(ang) * d, stroke(rgb((255, 222, 150)), 5))


class Bridge(World):
    name = "bridge"
    actions = dict(intro="reach", work="carry", fail="fall", despair="despair", insight="kneel",
                   push="carry", triumph="celebrate")
    A, B, N = -190, 430, 13

    def hero(self, p, action, t):
        if p < 0:
            return (self.A - 60 + p * 1500, 0.0, 1)
        x = self.A - 60 + clamp01(p) * (self.B - self.A + 190)
        return (x, 0.0, 1)

    def back(self, canvas, p, t, ctx):
        rays(canvas, self.B + 220, -260, t, ctx["glory"])
        glow(canvas, (self.A + self.B) / 2, 700, 620, (6, 4, 18), 0.7)
        left = [(-780, 0), (self.A, 0), (self.A - 30, 260), (self.A - 90, 700)]
        right = [(self.B + 90, 700), (self.B + 30, 260), (self.B, 0), (980, 0)]
        for surf in (left, right):
            terrain(canvas, surf, self.seed + len(surf) + int(surf[0][0]), rocks=50)
            tufts(canvas, [q for q in surf if q[1] == 0], self.seed, t, ctx["wind"])
        grove(canvas, [(-520, 0, 1.0), (self.B + 420, 0, 1.1)], self.seed, p, t, ctx)
        hx = self.B + 230
        outlined(canvas, poly([(hx - 90, 0), (hx - 90, -150), (hx, -235), (hx + 90, -150), (hx + 90, 0)]), rgb((88, 66, 102)), 6)
        glow(canvas, hx, -80, 150, (255, 205, 120), 0.75)
        outlined(canvas, poly([(hx - 30, 0), (hx - 30, -88), (hx + 30, -88), (hx + 30, 0)]), rgb((255, 214, 138)), 5)
        for x in (self.A - 14, self.B + 14):
            limb(canvas, [(x, 0), (x, -150)], rgb((150, 110, 90)), 17, 7)
        sag = [(lerp(self.A - 14, self.B + 14, i / 24), -138 + math.sin(math.pi * i / 24) * 92 + math.sin(t * 2 + i * .3) * 3) for i in range(25)]
        canvas.drawPath(poly(sag, close=False), stroke(rgb((206, 176, 140)), 7))
        step = (self.B - self.A) / self.N
        built = int(clamp01(p) * self.N + 0.999)
        for i in range(self.N):
            x = self.A + i * step
            y = math.sin(math.pi * (i + .5) / self.N) * 16
            if i < built:
                outlined(canvas, poly([(x + 3, y), (x + step - 3, y), (x + step - 3, y + 24), (x + 3, y + 24)]), rgb((168, 120, 92)), 4)
                canvas.drawLine(x + step / 2, y, x + step / 2, -138 + math.sin(math.pi * (i + .5) / self.N) * 92, stroke(rgb((206, 176, 140), .8), 4))
            elif ctx["action"] == "fall" and i < built + 4:
                lt = (ctx["local"] + i * .17) % 1.6
                canvas.save()
                canvas.translate(x, lt * lt * 340)
                canvas.rotate(lt * 150)
                outlined(canvas, poly([(0, 0), (step - 6, 0), (step - 6, 22), (0, 22)]), rgb((168, 120, 92)), 4)
                canvas.restore()

    def front(self, canvas, p, t, ctx):
        if ctx["action"] == "carry" and "hands" in ctx:
            (ax, ay), (bx, by) = ctx["hands"]["hand_l"], ctx["hands"]["hand_r"]
            y = min(ay, by) - 14
            outlined(canvas, poly([(ax - 46, y - 14), (bx + 46, y - 18), (bx + 46, y + 8), (ax - 46, y + 12)]), rgb((182, 132, 100)), 5)


class Lantern(World):
    name = "lantern"
    actions = dict(intro="walk", work="walk", fail="kneel", despair="despair", insight="think",
                   push="walk", triumph="celebrate")

    def hero(self, p, action, t):
        return (-380 + p * 900, 0.0, 1)

    def adjust_pose(self, pose, action):
        if action == "walk":
            pose = dict(pose, hr=(80, -214), lean=0.12)
        return pose

    def back(self, canvas, p, t, ctx):
        for layer, (tone, h) in enumerate((((46, 46, 82), 620), ((30, 28, 56), 460))):
            for i in range(14):
                x = -900 + i * 142 + noise(self.seed + i + layer * 30) * 90
                th = h * (0.65 + noise(i * 3 + layer) * 0.6)
                sway = math.sin(t * 1.4 + i) * ctx["wind"] * 26
                pts = [(x, -th + 0)]
                for k in range(1, 6):
                    pts.append((x + k * 17 + sway * (1 - k / 5), -th + k * th * .17))
                    pts.append((x + k * 6, -th + k * th * .17))
                mirrored = [(2 * x - px + 2 * sway * 0, py) for px, py in pts[1:]]
                canvas.drawPath(poly(pts + [(x, -20)] + mirrored[::-1]), fill(rgb(mix(tone, (120, 100, 150), ctx["glory"] * 0.5))))
        rays(canvas, 640, -360, t, ctx["glory"])
        surf = [(-800, 0), (1000, 0)]
        terrain(canvas, surf, self.seed, grass=(64, 112, 108), soil=(58, 44, 66))
        tufts(canvas, surf, self.seed, t, ctx["wind"], (64, 112, 108))
        for i in range(6):
            x = -270 + i * 180
            lit = ctx["glory"] > 0.3 or x < -380 + p * 900 - 40
            limb(canvas, [(x, 0), (x, -250)], rgb((86, 72, 112)), 12, 6)
            if lit:
                glow(canvas, x, -272, 190, (255, 190, 100), 0.62)
            outlined(canvas, poly([(x - 22, -250), (x - 29, -296), (x, -318), (x + 29, -296), (x + 22, -250)]),
                     rgb((255, 222, 150) if lit else (70, 68, 100)), 5)

    def front(self, canvas, p, t, ctx):
        if "hands" not in ctx:
            return
        hx, hy = ctx["hands"]["hand_r"]
        if ctx["action"] in ("despair",):
            hx, hy = hx + 30, -44
        flick = 1 + math.sin(t * 13) * .06 + math.sin(t * 31) * .04
        low = {"kneel": 0.45, "despair": 0.3, "think": 0.7}.get(ctx["action"], 1.0)
        dark = 0.72 * (1 - ctx["glory"])
        shader = skia.GradientShader.MakeRadial((hx, hy), 760 * (0.55 + 0.45 * low), [rgb((6, 5, 22), 0.0), rgb((6, 5, 22), dark)], [0.22, 1.0])
        canvas.drawRect(ltrb(-1600, -2000, 1800, 1600), skia.Paint(Shader=shader))
        glow(canvas, hx, hy + 30, 260 * low * flick, (255, 188, 96), 0.55)
        canvas.drawLine(hx, hy, hx, hy + 18, stroke(OUTLINE, 5))
        outlined(canvas, poly([(hx - 20, hy + 18), (hx + 20, hy + 18), (hx + 26, hy + 62), (hx - 26, hy + 62)]), rgb((120, 92, 130)), 5)
        canvas.drawOval(ltrb(hx - 11 * flick, hy + 56 - 34 * flick * low, hx + 11 * flick, hy + 56), fill(rgb((255, 228, 150)), 2))

    def interest(self, p):
        return (-380 + p * 900 + 190, -200)


class Dig(World):
    name = "dig"
    actions = dict(intro="walk", work="dig", fail="despair", despair="despair", insight="think",
                   push="dig", triumph="celebrate")
    GEM = 330

    def _face(self, p):
        return -180 + clamp01(p) * 560

    def hero(self, p, action, t):
        if p < 0:
            return (-285 + p * 900, 0.0, 1)
        x = self._face(p) - 105
        if action in ("despair", "think"):
            x -= 60
        return (x, 0.0, 1)

    def back(self, canvas, p, t, ctx):
        surf = [(-800, -520), (1000, -520)]
        terrain(canvas, surf, self.seed, soil=(92, 62, 66), rocks=200)
        tufts(canvas, surf, self.seed, t, ctx["wind"])
        grove(canvas, [(-430, -520, .9), (60, -520, 1.15), (540, -520, .75)], self.seed, p, t, ctx)
        face = self._face(p)
        tunnel = [(-520, 8), (-520, -384), (-260, -410)]
        tunnel += [(face + (noise(self.seed + i) - .5) * 34, -390 + i * 66) for i in range(7)]
        tunnel += [(-260, 8)]
        outlined(canvas, poly(tunnel), rgb((34, 22, 42)), 10)
        gx = self.GEM + 130
        near = clamp01(p)
        glow(canvas, gx, -190, 210 + 240 * near, self.accent, 0.25 + 0.5 * near)
        for i in range(11):
            x = gx - 90 + noise(self.seed + i * 2) * 190
            y = -340 + noise(self.seed + i * 5) * 300
            r = 22 + noise(i) * 32
            outlined(canvas, poly([(x, y - r * 1.4), (x + r * .7, y - r * .2), (x + r * .35, y + r), (x - r * .35, y + r), (x - r * .7, y - r * .2)]),
                     rgb(mix(self.accent, (255, 255, 255), noise(i * 9) * .55)), 4)
            canvas.drawLine(x - r * .2, y - r, x - r * .4, y + r * .4, stroke(rgb((255, 255, 255), .7), 4))
        for x in range(-440, int(face) - 90, 230):
            for px in (x, x + 120):
                limb(canvas, [(px, -4), (px, -380)], rgb((146, 104, 80)), 16, 7)
            limb(canvas, [(x - 14, -380), (x + 134, -380)], rgb((164, 118, 90)), 18, 7)
            glow(canvas, x + 60, -330, 190, (255, 196, 110), 0.5)
            canvas.drawCircle(x + 60, -346, 13, fill(rgb((255, 224, 156))))

    def front(self, canvas, p, t, ctx):
        if ctx["action"] == "dig" and "hands" in ctx:
            hx, hy = ctx["hands"]["hand_r"]
            a = ctx["pose"].get("tool", 0.0)
            ex, ey = hx + math.cos(a) * 70, hy + math.sin(a) * 70
            limb(canvas, [(hx, hy), (ex, ey)], rgb((196, 150, 108)), 11, 6)
            nx, ny = -math.sin(a), math.cos(a)
            limb(canvas, [(ex - nx * 46 - 10 * math.cos(a), ey - ny * 46 - 10 * math.sin(a)), (ex, ey), (ex + nx * 46 - 10 * math.cos(a), ey + ny * 46 - 10 * math.sin(a))], rgb((188, 196, 224)), 9, 6)
            k = (ctx["local"] * 1.25) % 1.0
            if k > 0.8:
                for i in range(10):
                    d = (k - 0.8) * 5
                    x = self._face(p) - d * (40 + noise(i) * 90)
                    y = ey - 40 + noise(i * 3) * 80 + d * d * 90
                    outlined(canvas, poly([(x - 9, y), (x, y - 10), (x + 10, y + 3), (x, y + 9)]), rgb(SOIL), 3)

    def interest(self, p):
        return (self._face(p) + 80, -200)


class Sea(World):
    name = "sea"
    actions = dict(intro="row", work="row", fail="despair", despair="despair", insight="think",
                   push="row", triumph="celebrate")

    def _wave(self, x, t, amp):
        return math.sin(x * 0.011 + t * 2.1) * amp + math.sin(x * 0.027 - t * 3.0) * amp * 0.35

    def _boat_x(self, p):
        return -330 + p * 700

    def hero(self, p, action, t):
        x = self._boat_x(p)
        return (x, self._wave(x, t, self._amp) - 8, 1)

    _amp = 22.0

    def adjust_pose(self, pose, action):
        if action in ("think", "despair"):
            return dict(pose, hip=(-16, -56), fl=(58, -6), fr=(74, -6))
        return pose

    def back(self, canvas, p, t, ctx):
        self._amp = 14 + 46 * ctx["storm"]
        ix = 640
        rays(canvas, ix, -420, t, max(ctx["glory"], 0.25))
        outlined(canvas, poly([(ix - 260, 60), (ix - 150, -90), (ix + 20, -130), (ix + 260, 60)]), rgb((72, 70, 104)), 6)
        outlined(canvas, poly([(ix - 46, -100), (ix - 28, -390), (ix + 28, -390), (ix + 46, -100)]), rgb((226, 220, 238)), 6)
        for y in (-300, -200):
            canvas.drawRect(ltrb(ix - 38, y, ix + 38, y + 40), fill(rgb(self.accent)))
        a = math.sin(t * 0.8) * 0.5 + math.pi
        canvas.drawPath(poly([(ix, -415), (ix + math.cos(a - .12) * 1100, -415 + math.sin(a - .12) * 1100),
                              (ix + math.cos(a + .12) * 1100, -415 + math.sin(a + .12) * 1100)]), fill(rgb((255, 238, 180), .17), 10))
        glow(canvas, ix, -415, 130, (255, 232, 160), 0.9)
        outlined(canvas, poly([(ix - 36, -390), (ix - 30, -446), (ix, -470), (ix + 30, -446), (ix + 36, -390)]), rgb((255, 232, 164)), 5)
        self._water(canvas, t * 0.8, -26, (58, 76, 126), 0.95, 3.0)

    def _water(self, canvas, t, base, color, alpha, shift):
        pts = [(x, base + self._wave(x + shift * 90, t, self._amp)) for x in range(-900, 1141, 24)]
        canvas.drawPath(poly(pts + [(1140, 1500), (-900, 1500)]), vgrad(base - 40, 800, [color, (16, 18, 46)], alpha=alpha))
        canvas.drawPath(poly(pts, close=False), stroke(rgb((206, 226, 255), 0.75), 6))

    def front(self, canvas, p, t, ctx):
        x = self._boat_x(p)
        y = self._wave(x, t, self._amp)
        tilt = math.degrees(math.atan2(self._wave(x + 60, t, self._amp) - self._wave(x - 60, t, self._amp), 120))
        canvas.save()
        canvas.translate(x, y)
        canvas.rotate(tilt * 0.8)
        hull = poly([(-190, -58), (215, -58), (245, -88), (168, 40), (-140, 40)])
        outlined(canvas, hull, rgb((158, 104, 86)), 7)
        for yy in (-24, 8):
            canvas.drawLine(-160, yy, 190, yy, stroke(rgb((60, 34, 44), .8), 5))
        canvas.restore()
        if ctx["action"] == "row" and "hands" in ctx:
            hx, hy = ctx["hands"]["hand_r"]
            dx, dy = hx - 70 - hx, 0
            limb(canvas, [(hx + 12, hy - 24), (hx - 96, y + 46 + math.sin(t * 3.6) * 22)], rgb((204, 160, 112)), 11, 6)
        self._water(canvas, t, 22, (44, 62, 112), 0.90, 0.0)

    def interest(self, p):
        return (self._boat_x(p) + 230, -200)


WORLDS = {w.name: w for w in (Climb, Boulder, Wall, Bridge, Lantern, Dig, Sea)}
