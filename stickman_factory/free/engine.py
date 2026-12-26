"""Free-scene engine: no fixed worlds. A scene JSON describes shapes, actors, particles, camera and sound."""
from __future__ import annotations

import math
import random
import subprocess
import wave

import cv2
import numpy as np
import skia

from .music import compose

W, H, FPS, SR = 1080, 1920, 30, 44100
# joint angles in degrees, 0 = down, positive = towards the facing side:
# torso lean, left arm (upper, fore), right arm, left leg (thigh, shin), right leg, hip drop
POSES = {
    "stand": (0, -15, -5, 15, 5, -8, -4, 8, 4, 0),
    "walk_a": (6, 35, 60, -35, -10, -30, -45, 35, 15, 0),
    "walk_b": (6, -35, -10, 35, 60, 35, 15, -30, -45, 0),
    "reach": (12, 100, 110, 130, 140, -15, -5, 25, 5, 0),
    "push": (35, 80, 95, 95, 100, -45, -30, 20, -10, 20),
    "pull": (-25, 70, 80, 85, 95, 30, 10, 50, 0, 30),
    "crouch": (40, 30, 80, 45, 90, 70, -40, 80, -30, 90),
    "sit": (-5, 25, 60, 35, 70, 90, 0, 80, -5, 130),
    "cheer": (-5, -140, -160, 140, 160, -20, -8, 20, 8, 0),
    "fall": (-70, -120, -100, 110, 140, 40, 70, 75, 40, 100),
}


def ease(u):
    return u * u * (3 - 2 * u)


def track(keys, t, name, default):
    pts = [(k["t"], k[name]) for k in keys if name in k]
    if not pts:
        return default
    if t <= pts[0][0]:
        return pts[0][1]
    for (t0, a), (t1, b) in zip(pts, pts[1:]):
        if t <= t1:
            return a + (b - a) * ease((t - t0) / max(t1 - t0, 1e-6))
    return pts[-1][1]


def color(h, a=1.0):
    h = h.lstrip("#")
    return skia.ColorSetARGB(int(255 * max(0, min(1, a))), *(int(h[i:i + 2], 16) for i in (0, 2, 4)))


def paint(style, col, a=1.0, width=0):
    p = skia.Paint(AntiAlias=True, Color=color(col, a))
    if width:
        p.setStyle(skia.Paint.kStroke_Style)
        p.setStrokeWidth(width)
        p.setStrokeCap(skia.Paint.kRound_Cap)
        p.setStrokeJoin(skia.Paint.kRound_Join)
    if style == "chalk":
        p.setPathEffect(skia.DiscretePathEffect.Make(14, 2.5))
    if style == "paper":
        p.setImageFilter(skia.ImageFilters.DropShadow(8, 12, 6, 6, 0x60000000))
    return p


def draw(c, style, path, col, a, width):
    if style == "neon":
        glow = paint(style, col, a * .55, (width or 6) + 16)
        glow.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 14))
        c.drawPath(path, glow)
    c.drawPath(path, paint(style, col, a, width))


def obj(c, style, o, t):
    k = o.get("keys", [])
    x, y, s, r, a = (track(k, t, n, o.get(n, d)) for n, d in (("x", 540), ("y", 960), ("s", 1), ("r", 0), ("a", 1)))
    if a <= 0:
        return
    c.save()
    c.translate(x, y)
    c.rotate(r)
    c.scale(s, s)
    col, kind, width = o.get("color", "#ffffff"), o.get("type", "circle"), o.get("width", 0)
    p = skia.Path()
    if kind == "circle":
        p.addCircle(0, 0, o.get("radius", 60))
    elif kind == "rect":
        w, h = o.get("w", 100), o.get("h", 100)
        p.addRoundRect(skia.Rect.MakeXYWH(-w / 2, -h / 2, w, h), o.get("round", 8), o.get("round", 8))
    else:  # line or poly, points relative to (x, y)
        pts = o.get("points", [[-50, 0], [50, 0]])
        p.moveTo(*pts[0])
        for q in pts[1:]:
            p.lineTo(*q)
        if kind == "poly":
            p.close()
        else:
            width = width or 8
    draw(c, style, p, col, a, width)
    c.restore()


def actor(c, style, d, t):
    k = sorted(d.get("keys", []), key=lambda q: q["t"]) or [{"t": 0}]
    x, y = track(k, t, "x", 540), track(k, t, "y", 1400)
    poses = [(q["t"], q["pose"]) for q in k if q.get("pose") in POSES or q.get("pose") == "walk"] or [(0, "stand")]

    def vec(name, at):
        if name == "walk":
            u = .5 - .5 * math.cos(at * math.pi * 2.6)
            return np.array(POSES["walk_a"]) * (1 - u) + np.array(POSES["walk_b"]) * u
        return np.array(POSES[name], float)

    i = max([n for n, (pt, _) in enumerate(poses) if pt <= t], default=0)
    v = vec(poses[i][1], t)
    if i:  # blend in from the previous pose
        x1 = min(1, (t - poses[i][0]) / .55)
        u = 1 - math.exp(-6 * x1) * math.cos(9 * x1) * (1 - x1)  # anticipation-free spring with overshoot
        v = vec(poses[i - 1][1], t) * (1 - u) + v * u
    size, face, col = d.get("size", 1.0), d.get("face", 1), d.get("color", "#ffffff")
    c.save()
    c.translate(x, y + v[9] + 3 * math.sin(t * 2.2))
    c.scale(size * face, size)

    def limb(start, a1, a2, length):
        pts = [np.array(start, float)]
        for ang in (a1, a2):
            rad = math.radians(ang)
            pts.append(pts[-1] + length * np.array([math.sin(rad), math.cos(rad)]))
        p = skia.Path()
        p.moveTo(*pts[0])
        for q in pts[1:]:
            p.lineTo(*q)
        draw(c, style, p, col, 1, 17)

    lean = math.radians(v[0])
    hip = (0, -170)
    neck = (math.sin(lean) * 140, -170 - math.cos(lean) * 140)
    limb(hip, v[5], v[6], 88)
    limb(hip, v[7], v[8], 88)
    body = skia.Path()
    body.moveTo(*hip)
    body.lineTo(*neck)
    draw(c, style, body, col, 1, 19)
    limb(neck, v[1], v[2], 72)
    limb(neck, v[3], v[4], 72)
    head = skia.Path()
    head.addCircle(neck[0] + math.sin(lean) * 52, neck[1] - math.cos(lean) * 52, 42)
    draw(c, style, head, col, 1, 0)
    hx, hy = neck[0] + math.sin(lean) * 52, neck[1] - math.cos(lean) * 52
    blink = .15 if (t % 2.9) < .12 else 1
    for ex in (8, 27):
        c.drawOval(skia.Rect.MakeXYWH(hx + ex - 4, hy - 8 - 7 * blink, 8, 14 * blink), paint("flat", "#141428"))
    c.restore()


def particles(c, style, cfg, t, seed):
    rng = random.Random(seed)
    vx, vy, size = cfg.get("vx", 0), cfg.get("vy", 100), cfg.get("size", 6)
    for _ in range(min(300, int(cfg.get("count", 0)))):
        sp = rng.uniform(.5, 1.5)
        x = (rng.uniform(0, W) + vx * t * sp) % W
        y = (rng.uniform(0, H) + vy * t * sp) % H
        p = skia.Path()
        p.addCircle(x, y, size * sp)
        c.drawPath(p, paint("flat", cfg.get("color", "#ffffff"), .55))


def caption(c, text, t):
    if not text:
        return
    font = skia.Font(skia.Typeface("DejaVu Sans", skia.FontStyle.Bold()), 62)
    lines, cur = [], ""
    for word in text.split():
        if cur and font.measureText(f"{cur} {word}") > W - 160:
            lines.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}".strip()
    lines.append(cur)
    a = min(1, t / .4)
    for n, line in enumerate(lines):
        x, y = (W - font.measureText(line)) / 2, 300 + n * 84 + (1 - ease(a)) * 30
        outline = skia.Paint(AntiAlias=True, Color=color("#000000", a), Style=skia.Paint.kStroke_Style, StrokeWidth=9)
        c.drawString(line, x, y, font, outline)
        c.drawString(line, x, y, font, skia.Paint(AntiAlias=True, Color=color("#ffffff", a)))


def tree(c, style, o, t, wind):
    """Procedural tree with trunk, branches, leaf clusters and roots; sways with the wind."""
    rng = random.Random(int(o.get("seed", 3)))
    leaf, bark = o.get("color", "#2f9e66"), o.get("bark", "#8a5a44")

    def branch(x, y, ang, length, width, depth, roots):
        sway = 0 if roots else math.sin(t * 3 + depth) * wind * 5 + wind * 3
        ang += sway
        x2, y2 = x + math.sin(math.radians(ang)) * length, y - math.cos(math.radians(ang)) * length
        p = skia.Path()
        p.moveTo(x, y)
        p.quadTo((x + x2) / 2 + rng.uniform(-.2, .2) * length, (y + y2) / 2, x2, y2)
        c.drawPath(p, paint("flat", "#24150f", 1, width + 7))
        c.drawPath(p, paint("flat", bark, 1, width))
        c.drawPath(p, paint("flat", "#ffd9b0", .18, max(1, width * .25)))
        if depth:
            for side in (-1, 1):
                branch(x2, y2, ang + side * rng.uniform(20, 48), length * .74, width * .62, depth - 1, roots)
        elif not roots:
            for col, dx, dy, n in (("#0d3b2a", 6, 14, 16), (leaf, 0, 0, 22), ("#c9f7a0", -8, -14, 7)):
                for _ in range(n):
                    lx = x2 + dx + rng.gauss(0, 30) + math.sin(t * 5 + rng.random() * 6) * (1 + 6 * wind)
                    ly = y2 + dy + rng.gauss(0, 20)
                    c.drawOval(skia.Rect.MakeXYWH(lx - 12, ly - 8, 24, 16), paint("flat", col, .92))

    k = o.get("keys", [])
    x, y, size, rot = (track(k, t, n, o.get(n, d)) for n, d in (("x", 700), ("y", 1400), ("s", 1), ("r", 0)))
    c.save()
    c.translate(x, y)
    c.rotate(rot)
    c.scale(size, size)
    depth = max(0, min(1, o.get("roots", .7)))
    for ang in (115, 155, 205, 245):
        branch(0, 0, ang, 60 + 130 * depth, 16 + 14 * depth, 2, True)
    branch(0, 0, rng.uniform(-6, 6), o.get("height", 230), 52, 4, False)
    c.restore()


def ground(c, o, seed):
    """Layered soil with rocks and grass."""
    rng = random.Random(seed)
    y = o.get("y", 1400)
    soil = skia.Paint(AntiAlias=True, Shader=skia.GradientShader.MakeLinear(
        [(0, y), (0, y + 520)], [color(o.get("color", "#5a3d46")), color("#170f1c")]))
    c.drawRect(skia.Rect.MakeLTRB(-600, y, W + 600, H + 600), soil)
    for _ in range(70):
        rx, ry, r = rng.uniform(-300, W + 300), rng.uniform(y + 60, H + 200), rng.uniform(10, 46)
        c.drawOval(skia.Rect.MakeXYWH(rx, ry, r * 1.7, r), paint("flat", "#000000", .28))
        c.drawOval(skia.Rect.MakeXYWH(rx + 4, ry + 2, r * 1.2, r * .5), paint("flat", "#ffffff", .07))
    for _ in range(420):
        gx = rng.uniform(-600, W + 600)
        c.drawLine(gx, y + 8, gx + rng.uniform(-9, 9), y - rng.uniform(5, 26), paint("flat", o.get("grass", "#4f9d55"), 1, 4))


def clouds(c, amount, t, wind, seed):
    rng = random.Random(seed)
    for _ in range(int(amount * 22)):
        x = (rng.uniform(0, W + 600) + t * (20 + 160 * wind) * rng.uniform(.5, 1.5)) % (W + 600) - 300
        y, r = rng.uniform(0, 620), rng.uniform(90, 210)
        p = paint("flat", "#8d93b8", .16)
        p.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, 30))
        c.drawOval(skia.Rect.MakeXYWH(x, y, r * 2.2, r), p)


def post(frame, rng):
    """Bloom, vignette and film grain (OpenCV)."""
    rgb = frame[:, :, :3]
    small = cv2.resize(rgb, (W // 6, H // 6), interpolation=cv2.INTER_AREA)
    glow = cv2.GaussianBlur(cv2.subtract(small, np.full_like(small, 110)), (0, 0), 7)
    rgb = cv2.add(rgb, cv2.resize(glow, (W, H)))
    rgb = cv2.multiply(rgb, VIGNETTE, scale=1 / 255)
    grain = cv2.resize(rng.integers(0, 9, (H // 3, W // 3), np.uint8), (W, H), interpolation=cv2.INTER_NEAREST)
    return cv2.add(rgb, cv2.merge([grain] * 3))


_yy, _xx = np.mgrid[0:H, 0:W]
VIGNETTE = cv2.merge([(255 * np.clip(1.15 - .45 * (((_xx - W / 2) / (W / 2)) ** 2 + ((_yy - H / 2) / (H / 2)) ** 2), .45, 1)).astype(np.uint8)] * 3)


def render(story, out_path):
    wav = f"{out_path}.wav"
    compose(story, wav)
    grain_rng = np.random.default_rng(story.get("seed", 1))
    ff = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}", "-r", str(FPS),
                           "-i", "-", "-i", wav, "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
                           "-af", "loudnorm=I=-14:TP=-1.5", "-ar", "48000", "-c:a", "aac", "-shortest", str(out_path)],
                          stdin=subprocess.PIPE)
    surface = skia.Surface(W, H)
    style = story.get("style", "flat")
    for n, s in enumerate(story["scenes"]):
        for i in range(int(s["dur"] * FPS)):
            t = i / FPS
            with surface as c:
                top, bottom = s.get("bg", ["#101020", "#303050"])
                c.drawPaint(skia.Paint(Shader=skia.GradientShader.MakeLinear([(0, 0), (0, H)], [color(top), color(bottom)])))
                cam = s.get("camera", [])
                z, cx, cy = track(cam, t, "zoom", 1), track(cam, t, "x", 540), track(cam, t, "y", 960)
                wind = float(s.get("wind", 0))
                clouds(c, float(s.get("clouds", 0)), t, wind, n + 7)
                c.save()
                shake = sum(math.exp(-(t - e["t"]) * 7) * 26 for e in s.get("sfx", [])
                            if e.get("kind") in ("hit", "thunder") and 0 <= t - e["t"] < .8)
                c.translate(W / 2 + math.sin(t * 71) * shake, H / 2 + math.cos(t * 53) * shake)
                c.scale(z, z)
                c.translate(-cx, -cy)
                for o in s.get("objects", []):
                    if o.get("type") == "tree":
                        tree(c, style, o, t, wind)
                    elif o.get("type") == "ground":
                        ground(c, o, 5)
                    else:
                        obj(c, style, o, t)
                for d in s.get("actors", []):
                    actor(c, style, d, t)
                c.restore()
                particles(c, style, s.get("particles", {}), t, n + 1)
                for e in s.get("sfx", []):
                    if e.get("kind") == "thunder" and 0 <= t - e["t"] < .25:
                        c.drawColor(color("#ffffff", .7 * (1 - (t - e["t"]) / .25)))
            frame = np.frombuffer(surface.makeImageSnapshot().tobytes(), np.uint8).reshape(H, W, 4)
            text = skia.Surface(W, H)
            with text as c:
                c.drawImage(skia.Image.fromarray(np.dstack([post(frame, grain_rng), np.full((H, W), 255, np.uint8)]),
                                                 colorType=skia.kBGRA_8888_ColorType), 0, 0)
                caption(c, s.get("caption", ""), t)
            ff.stdin.write(text.makeImageSnapshot().tobytes())
    ff.stdin.close()
    if ff.wait():
        raise RuntimeError("ffmpeg failed")
    subprocess.run(["rm", "-f", wav])
