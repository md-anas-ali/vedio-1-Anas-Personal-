"""Skia drawing: AI-defined shapes, the stickman, weather, captions."""
from __future__ import annotations

import math
import random
from pathlib import Path

import skia

from .scene import H, W, path_commands
from .stage import FORE, HEAD_R, SHIN, THIGH, TORSO, UPPER

FONTS = ("/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")


def typeface():
    for f in FONTS:
        if Path(f).exists():
            return skia.Typeface.MakeFromFile(f)
    return skia.Typeface("sans-serif", skia.FontStyle.Bold())


FACE = typeface()


def color(value: str, opacity: float = 1.0) -> int:
    if not value or value == "none":
        return skia.ColorTRANSPARENT
    v = value.lstrip("#")
    alpha = int(v[6:8], 16) if len(v) == 8 else 255
    return skia.Color(int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16), int(alpha * max(0.0, min(1.0, opacity))))


def dark(value: str) -> bool:
    if not value or value == "none":
        return False
    v = value.lstrip("#")
    return 0.299 * int(v[0:2], 16) + 0.587 * int(v[2:4], 16) + 0.114 * int(v[4:6], 16) < 90


def light(value: str) -> bool:
    if not value or value == "none":
        return False
    v = value.lstrip("#")
    return 0.299 * int(v[0:2], 16) + 0.587 * int(v[2:4], 16) + 0.114 * int(v[4:6], 16) > 185


def fill_paint(value: str, opacity=1.0, blur=0.0):
    paint = skia.Paint(AntiAlias=True, Color=color(value, opacity))
    if blur:
        paint.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, blur))
    return paint


def line_paint(value: str, width: float, opacity=1.0):
    return skia.Paint(AntiAlias=True, Color=color(value, opacity), Style=skia.Paint.kStroke_Style, StrokeWidth=width,
                      StrokeCap=skia.Paint.kRound_Cap, StrokeJoin=skia.Paint.kRound_Join)


def make_path(commands: list):
    build = skia.PathBuilder() if hasattr(skia, "PathBuilder") else None
    path = build if build is not None else skia.Path()
    for key, n in commands:
        if key == "M":
            path.moveTo(*n)
        elif key == "L":
            path.lineTo(*n)
        elif key == "C":
            path.cubicTo(*n)
        elif key == "Q":
            path.quadTo(*n)
        else:
            path.close()
    return path.detach() if build is not None else path


def bounds_center(s: dict) -> tuple:
    from .stage import part_bounds

    a, b, c, d = part_bounds([{k: v for k, v in s.items() if k != "repeat"}])
    return (a + c) / 2, (b + d) / 2


def draw_parts(canvas, parts: list, t: float, glows: list) -> None:
    for i, s in enumerate(parts):
        rep = s.get("repeat") or {"count": 1}
        for k in range(rep["count"]):
            canvas.save()
            canvas.translate(k * rep.get("dx", 0), k * rep.get("dy", 0))
            draw_shape(canvas, s, t, k * 0.73 + i * 0.11, glows)
            canvas.restore()


def draw_shape(canvas, s: dict, t: float, phase: float, glows: list) -> None:
    kind, opacity = s["type"], s.get("opacity", 1.0)
    anim = s.get("anim")
    if anim or s.get("rot"):
        cx, cy = bounds_center(s)
    if anim:
        what, speed, amount = anim["type"], float(anim.get("speed", 1)), float(anim.get("amount", 10))
        w = t * speed * 2 * math.pi + phase
        if what == "spin":
            canvas.rotate(t * speed * 360 % 360, cx, cy)
        elif what == "sway":  # swings around the bottom, like a plant or a flag pole
            bottom = cy + (cy - _top(s))
            canvas.rotate(amount * math.sin(w), cx, bottom)
        elif what == "bob":
            canvas.translate(0, amount * math.sin(w))
        elif what == "wave":
            canvas.translate(amount * math.sin(w), amount * 0.25 * math.cos(w))
        elif what in ("pulse", "flicker"):
            k = 1 + amount / 100 * math.sin(w) * (math.sin(w * 2.7) if what == "flicker" else 1)
            canvas.translate(cx, cy)
            canvas.scale(k, k)
            canvas.translate(-cx, -cy)
        elif what == "blink":
            opacity *= 1.0 if (t * speed + phase * 0.1) % 1 < 0.6 else 0.12
        elif what == "drift":  # keeps moving sideways and comes back from the other side
            canvas.translate((t * speed * amount * 10 + phase * 200) % 1600 - 800, 0)
    if s.get("rot"):
        canvas.rotate(s["rot"], cx, cy)

    if kind == "group":
        canvas.translate(s.get("x", 0), s.get("y", 0))
        draw_parts(canvas, s.get("parts") or [], t, glows)
        return
    fill, stroke = s.get("fill"), s.get("stroke")
    width = s.get("width", 6)
    if kind == "line":
        stroke, fill = stroke or fill or "#1b1b2e", None
    elif not fill and not stroke:
        fill = "#cccccc"
    paints = []
    if fill and fill != "none":
        paints.append(fill_paint(fill, opacity))
    if stroke and stroke != "none" and width:
        paints.append(line_paint(stroke, width, opacity))

    def shape(paint):
        if kind == "rect":
            rect = skia.Rect.MakeXYWH(s["x"], s["y"], s["w"], s["h"])
            canvas.drawRoundRect(rect, s.get("r", 0), s.get("r", 0), paint)
        elif kind == "circle":
            canvas.drawCircle(s["x"], s["y"], abs(s["r"]), paint)
        elif kind == "ellipse":
            canvas.drawOval(skia.Rect.MakeXYWH(s["x"] - s["w"] / 2, s["y"] - s["h"] / 2, s["w"], s["h"]), paint)
        elif kind == "line":
            canvas.drawLine(s["x1"], s["y1"], s["x2"], s["y2"], paint)
        elif kind in ("poly", "path"):
            if kind == "poly":
                commands = [("M" if j == 0 else "L", p) for j, p in enumerate(s["points"])]
                if s.get("closed", True):
                    commands.append(("Z", []))
            else:
                commands = path_commands(s["d"])
            canvas.drawPath(make_path(commands), paint)
        elif kind == "text":
            font = skia.Font(FACE, s["size"])
            canvas.drawString(s["text"], s["x"] - font.measureText(s["text"]) / 2, s["y"], font, paint)

    value = fill if fill and fill != "none" else stroke
    if s.get("glow") and value and value != "none":
        halo = fill_paint(value, opacity * 0.75, s["glow"] * 0.6)
        if kind == "line" or not fill or fill == "none":
            halo = line_paint(value, width + s["glow"] * 0.5, opacity * 0.6)
            halo.setMaskFilter(skia.MaskFilter.MakeBlur(skia.kNormal_BlurStyle, s["glow"] * 0.4))
        shape(halo)
        matrix = canvas.getTotalMatrix()
        glows.append((matrix, lambda k, halo=halo, shape=shape: shape(halo)))
    for paint in paints:
        shape(paint)


def _top(s: dict) -> float:
    from .stage import part_bounds

    return part_bounds([{k: v for k, v in s.items() if k != "repeat"}])[1]


def draw_item(canvas, item, t: float, glows: list) -> None:
    if not item.visible:
        return
    canvas.save()
    canvas.translate(item.x, item.y)
    canvas.scale(item.scale * item.flip, item.scale)
    left, top, right, bottom = item.box
    if item.rot:
        canvas.rotate(item.rot, (left + right) / 2, (top + bottom) / 2)
    if item.broken is None:
        draw_parts(canvas, item.parts, t, glows)
    else:  # cut into pieces that fly apart and drop
        age = item.broken
        fade = max(0.0, 1 - age / 1.4)
        cols, rows = 3, 3
        w, h = max(1.0, right - left) / cols, max(1.0, bottom - top) / rows
        rnd = random.Random(7)
        for i in range(cols):
            for j in range(rows):
                vx, vy = (i - 1) * 260 + rnd.uniform(-90, 90), -420 + j * 120 + rnd.uniform(-90, 90)
                dy = min(vy * age + 900 * age * age, bottom - (top + (j + 1) * h))
                canvas.save()
                canvas.translate(vx * min(age, 0.9), dy)
                canvas.rotate(rnd.uniform(-300, 300) * min(age, 0.9), left + (i + .5) * w, top + (j + .5) * h)
                canvas.clipRect(skia.Rect.MakeXYWH(left + i * w, top + j * h, w, h))
                if fade > 0:
                    draw_parts(canvas, item.parts, t, [])
                canvas.restore()
    canvas.restore()


def joint(root: tuple, target: list, l1: float, l2: float, bend: int) -> tuple:
    """Two-bone inverse kinematics: (middle joint, end). bend +1/-1 picks which way it folds."""
    dx, dy = target[0], target[1]
    d = math.hypot(dx, dy) or 1.0
    reach = min(l1 + l2 - 0.5, max(abs(l1 - l2) + 0.5, d))
    base = math.atan2(dy, dx)
    a = math.acos(max(-1.0, min(1.0, (l1 * l1 + reach * reach - l2 * l2) / (2 * l1 * reach))))
    mid = (root[0] + l1 * math.cos(base + bend * a), root[1] + l1 * math.sin(base + bend * a))
    end = (root[0] + reach * math.cos(base), root[1] + reach * math.sin(base))
    return mid, end


def draw_actor(canvas, a, t: float, backing: str, speaking: float, glows: list) -> None:
    if not a.visible:
        return
    p, look = a.pose, a.look
    # keep the figure readable: change the line color only when it would vanish into the sky
    ink = look.get("ink") or ("#f4f4ff" if dark(backing) else "#1b1b2e")
    if dark(backing) and dark(ink):
        ink = "#f4f4ff"
    elif light(backing) and light(ink):
        ink = "#1b1b2e"
    skin = look.get("skin") or "#ffffff"
    canvas.save()
    canvas.translate(a.x, a.y)
    canvas.scale(a.face * a.scale, a.scale)
    canvas.translate(0, -p["hip"])
    canvas.rotate(p["roll"])
    lean = math.radians(p["lean"])
    neck = (math.sin(lean) * TORSO, -math.cos(lean) * TORSO)
    shoulder = (math.sin(lean) * (TORSO - 20), -math.cos(lean) * (TORSO - 20))
    limb = line_paint(ink, 22)

    def two(root, target, l1, l2, bend):
        mid, end = joint(root, target, l1, l2, bend)
        canvas.drawLine(*root, *mid, limb)
        canvas.drawLine(*mid, *end, limb)
        return end

    far = line_paint(ink, 22, 0.72)
    limb, near = far, limb
    two((0, 0), p["fl"], THIGH, SHIN, -1)
    hand = two(shoulder, p["hl"], UPPER, FORE, 1)
    canvas.drawCircle(*hand, 15, fill_paint(ink, 0.72))
    limb = near
    canvas.drawLine(0, 0, *neck, line_paint(ink, 26))
    if look.get("body"):  # clothes and gear, drawn around the hip, leaning with the torso
        canvas.save()
        canvas.rotate(p["lean"])
        draw_parts(canvas, look["body"], t, glows)
        canvas.restore()
    two((0, 0), p["fr"], THIGH, SHIN, -1)
    canvas.save()
    canvas.translate(*neck)
    canvas.rotate(p["lean"] + p["head"])
    canvas.translate(0, -HEAD_R - 6)
    canvas.drawCircle(0, 0, HEAD_R, fill_paint(skin))
    canvas.drawCircle(0, 0, HEAD_R, line_paint(ink, 15))
    draw_face(canvas, a.mood, t, speaking, "#f4f4ff" if dark(skin) else "#1b1b2e")
    if look.get("head"):  # hat, hair, helmet: drawn around the head centre
        draw_parts(canvas, look["head"], t, glows)
    canvas.restore()
    hand = two(shoulder, p["hr"], UPPER, FORE, 1)
    canvas.drawCircle(*hand, 15, fill_paint(ink))
    canvas.restore()


def draw_face(canvas, mood: str, t: float, speaking: float, ink: str) -> None:
    pen, fill = line_paint(ink, 7), fill_paint(ink)
    blink = (t + 0.4) % 3.3 < 0.11 or mood == "sleepy"
    for x in (-6, 34):  # features sit toward the facing side
        if blink:
            canvas.drawLine(x - 9, -9, x + 9, -9, pen)
        else:
            canvas.drawCircle(x, -10, 11 if mood in ("surprised", "scared") else 8, fill)
    brows = {"determined": (-34, -22), "angry": (-36, -20), "sad": (-22, -34), "scared": (-28, -40),
             "surprised": (-40, -40)}.get(mood)
    if brows:
        outer, inner = brows
        canvas.drawLine(-18, outer, 3, inner, pen)
        canvas.drawLine(46, outer, 25, inner, pen)
    if speaking > 0:
        canvas.drawOval(skia.Rect.MakeXYWH(2, 17, 26, 6 + 20 * speaking), fill)
        return
    if mood in ("surprised", "scared"):
        canvas.drawOval(skia.Rect.MakeXYWH(5, 16, 20, 24), pen)
    else:
        curve = {"happy": 20, "sad": -16, "angry": -12, "determined": 0, "sleepy": 4}.get(mood, 7)
        y = 34 if curve < 0 else 22
        canvas.drawPath(make_path([("M", [-5, y]), ("Q", [15, y + curve * 1.4, 35, y])]), pen)


def draw_sky(canvas, colors: list) -> None:
    if len(colors) == 1:
        canvas.clear(color(colors[0]))
        return
    paint = skia.Paint(Shader=skia.GradientShader.MakeLinear(
        points=[(0, 0), (0, 1500)], colors=[color(c) for c in colors]))
    canvas.drawRect(skia.Rect.MakeWH(W, H), paint)


def draw_weather(canvas, w: dict, t: float, seed: int) -> None:
    """Screen-space particles; every position is computed from the time, so frames repeat exactly."""
    kind, amount, wind = w["type"], w.get("amount", 0.5), w.get("wind", 0.15)
    rnd = random.Random(seed * 101 + len(kind))
    default = {"rain": "#bfe0ff", "snow": "#ffffff", "stars": "#fff7cf", "clouds": "#ffffff", "fog": "#dfe6ee",
               "leaves": "#d9822b", "bubbles": "#dff6ff", "embers": "#ff9d3c", "dust": "#d8c29a",
               "lightning": "#ffffff", "confetti": "#ff5a5f"}
    tint = w.get("color") or default[kind]
    if kind == "lightning":
        cycle = (t + seed) % 2.6
        if cycle < 0.09 or 0.18 < cycle < 0.24:
            canvas.drawRect(skia.Rect.MakeWH(W, H), fill_paint(tint, 0.25 + 0.4 * amount))
        return
    if kind == "fog":
        for i in range(6):
            x = (rnd.uniform(0, W) + t * (30 + 20 * i) * (1 if wind >= 0 else -1)) % 1700 - 300
            canvas.drawOval(skia.Rect.MakeXYWH(x, 500 + i * 190, 800, 230), fill_paint(tint, 0.3 * amount, 60))
        return
    if kind == "clouds":
        for _ in range(int(2 + 5 * amount)):
            x = (rnd.uniform(0, 1500) + t * rnd.uniform(14, 40)) % 1600 - 260
            y, k = rnd.uniform(280, 720), rnd.uniform(0.7, 1.3)
            paint = fill_paint(tint, 0.8, 4)
            for dx, dy, r in ((0, 0, 55), (60, -28, 70), (130, 0, 52), (65, 12, 62)):
                canvas.drawCircle(x + dx * k, y + dy * k, r * k, paint)
        return
    count = int({"rain": 260, "snow": 170, "stars": 110, "leaves": 30, "bubbles": 45, "embers": 60, "dust": 80,
                 "confetti": 110}[kind] * max(0.05, amount))
    for i in range(count):
        x0, y0, k = rnd.uniform(-200, W + 200), rnd.uniform(0, H), rnd.uniform(0.6, 1.4)
        if kind == "rain":
            y = (y0 + t * 1700 * k) % H
            x = (x0 + t * 700 * wind) % (W + 400) - 200
            canvas.drawLine(x, y, x + 45 * wind, y + 48 * k, line_paint(tint, 3.5, 0.7))
        elif kind == "stars":
            canvas.drawCircle(x0, y0 * 0.65, 2.6 * k, fill_paint(tint, 0.55 + 0.45 * math.sin(t * 2 * k + i)))
        else:
            speed = {"snow": 150, "leaves": 190, "bubbles": -170, "embers": -210, "dust": 12, "confetti": 330}[kind]
            y = (y0 + t * speed * k) % H
            x = (x0 + t * wind * (600 if kind == "dust" else 260) + 34 * math.sin(t * 2 * k + i)) % (W + 400) - 200
            if kind == "bubbles":
                canvas.drawCircle(x, y, 11 * k, line_paint(tint, 3, 0.8))
            elif kind in ("leaves", "confetti"):
                shade = ("#ff5a5f", "#ffd23f", "#3a86ff", "#4cc96f")[i % 4] if kind == "confetti" else tint
                canvas.save()
                canvas.rotate(t * 160 * k + i * 40, x, y)
                canvas.drawOval(skia.Rect.MakeXYWH(x - 12 * k, y - 6 * k, 24 * k, 12 * k), fill_paint(shade))
                canvas.restore()
            else:
                canvas.drawCircle(x, y, {"snow": 7, "embers": 4, "dust": 3}[kind] * k, fill_paint(tint, 0.85))


def text(canvas, value: str, x: float, y: float, size: float, fill: str, outline="#1b1b2e", stroke=10, alpha=1.0):
    """Centred text with an outline."""
    font = skia.Font(FACE, size)
    font.setEdging(skia.Font.Edging.kAntiAlias)
    left = x - font.measureText(value) / 2
    canvas.drawString(value, left, y, font, line_paint(outline, stroke, alpha))
    canvas.drawString(value, left, y, font, fill_paint(fill, alpha))


def caption(canvas, group: list, now: float, y: int = 1600, size: int = 62) -> None:
    font = skia.Font(FACE, size)
    space = font.measureText(" ")
    widths = [font.measureText(w["w"]) for w in group]
    total = sum(widths) + space * (len(group) - 1)
    k = min(1.0, (W - 120) / total)
    canvas.save()
    canvas.translate(W / 2, y)
    canvas.scale(k, k)
    x = -total / 2
    for w, width in zip(group, widths):
        on = w["s"] <= now < w["e"]
        canvas.drawString(w["w"], x, 0, font, line_paint("#1b1b2e", 11))
        canvas.drawString(w["w"], x, 0, font, fill_paint("#ffd23f" if on else "#ffffff"))
        x += width + space
    canvas.restore()


def bubble(canvas, value: str, kind: str, x: float, y: float, age: float) -> None:
    """Speech bubble or a big symbol above a head, in screen space."""
    k = min(1.0, 0.4 + age * 5)
    size = 90 if kind == "emote" else 46
    font = skia.Font(FACE, size)
    width = font.measureText(value)
    x = min(W - width / 2 - 40, max(width / 2 + 40, x))
    y = max(300, y)
    canvas.save()
    canvas.translate(x, y)
    canvas.scale(k, k)
    if kind == "emote":
        text(canvas, value, 0, 0, size, "#ffd23f", stroke=14)
    else:
        box = skia.Rect.MakeXYWH(-width / 2 - 30, -60, width + 60, 90)
        canvas.drawPath(make_path([("M", [-18, 26]), ("L", [0, 62]), ("L", [18, 26]), ("Z", [])]), fill_paint("#ffffff"))
        canvas.drawRoundRect(box, 40, 40, fill_paint("#ffffff"))
        canvas.drawRoundRect(box, 40, 40, line_paint("#1b1b2e", 6))
        canvas.drawString(value, -width / 2, 2, font, fill_paint("#1b1b2e"))
    canvas.restore()
