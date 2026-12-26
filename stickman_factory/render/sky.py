"""Screen-space background (sky, sun, clouds, mountains) and weather, with parallax."""
from __future__ import annotations

import math
import skia

from .draw import ltrb, H, W, fill, glow, mix, noise, poly, rgb, stroke, vgrad

# top, middle, horizon, sun colour, sun height (0..1 of screen), ambient tint, stars
TIMES = {
    "night": ((14, 16, 42), (34, 36, 82), (72, 66, 122), (215, 225, 255), 0.17, (30, 34, 90), 1.0),
    "storm": ((24, 28, 46), (50, 58, 84), (92, 102, 126), (170, 180, 210), 0.14, (30, 40, 70), 0.0),
    "dawn": ((66, 58, 128), (178, 112, 168), (255, 188, 150), (255, 226, 180), 0.50, (120, 70, 120), 0.3),
    "day": ((66, 122, 196), (140, 188, 232), (226, 240, 250), (255, 250, 225), 0.18, (80, 120, 170), 0.0),
    "golden": ((102, 66, 142), (232, 128, 142), (255, 214, 140), (255, 240, 195), 0.44, (150, 70, 90), 0.0),
    "dusk": ((30, 28, 72), (96, 60, 122), (214, 108, 116), (255, 170, 120), 0.52, (70, 40, 90), 0.6),
}


def time_look(a: str, b: str, k: float, hue_shift=(0, 0, 0)):
    A, B = TIMES[a], TIMES[b]
    out = []
    for i in range(7):
        if i in (4, 6):
            out.append(A[i] + (B[i] - A[i]) * k)
        else:
            c = mix(A[i], B[i], k)
            out.append(tuple(max(0, min(255, c[j] + hue_shift[j])) for j in range(3)))
    return out


def _cloud(canvas, x, y, s, color, alpha):
    paint = fill(rgb(color, alpha), 6 * s)
    path = skia.Path()
    for dx, dy, r in ((-90, 14, 52), (-35, -12, 72), (40, -4, 66), (100, 18, 46), (5, 24, 70)):
        path.addCircle(x + dx * s, y + dy * s, r * s)
    canvas.drawPath(path, paint)


def draw_sky(canvas, look, t: float, cam_x: float, cam_y: float, seed: int, storminess: float):
    top, midc, hor, sun, sun_h, ambient, stars = look
    canvas.drawRect(ltrb(0, 0, W, H), vgrad(0, H * 0.68, [top, midc, hor], [0.0, 0.55, 1.0]))
    if stars > 0.05:
        for i in range(90):
            x, y = noise(seed + i) * W, noise(seed + i * 3.7) * H * 0.45
            tw = 0.55 + 0.45 * math.sin(t * 2.0 + i)
            canvas.drawCircle(x, y, 1.5 + noise(i) * 2.2, fill(rgb((255, 255, 255), stars * tw * 0.85)))
    sx = W * (0.2 + 0.6 * noise(seed + 5)) - cam_x * 0.015
    sy = H * sun_h - cam_y * 0.03
    glow(canvas, sx, sy, 520, sun, 0.55 * (1 - storminess))
    glow(canvas, sx, sy, 190, sun, 0.8 * (1 - storminess))
    canvas.drawCircle(sx, sy, 62, fill(rgb(sun, 0.95 * (1 - storminess)), 2))
    # high thin cloud streaks
    for i in range(6):
        x = (noise(seed + i * 9) * (W + 800) + t * (8 + i * 3) - cam_x * 0.05) % (W + 800) - 400
        y = 200 + i * 150 + noise(seed + i) * 60
        canvas.drawOval(ltrb(x - 260, y - 13, x + 260, y + 13), fill(rgb(mix(hor, (255, 255, 255), 0.35), 0.20), 5))
    if storminess > 0.02:
        dark = mix(top, (90, 94, 122), 0.45)
        for row in range(2):
            for i in range(8):
                x = (i * 190 + t * (26 + row * 22) + noise(seed + i + row * 20) * 90 - cam_x * 0.1) % (W + 500) - 250
                _cloud(canvas, x, 50 + row * 110 + noise(i + row) * 50, 1.25 - row * 0.15,
                       mix(dark, top, 0.4 * (1 - row)), storminess * 0.93)
    # three mountain layers
    for layer, (base, amp, par) in enumerate(((1060, 270, 0.06), (1150, 210, 0.13), (1250, 150, 0.24))):
        col = mix(hor, top, 0.30 + layer * 0.26)
        pts = [(-20, H)]
        off = cam_x * par
        first = int((off - 100) // 130)
        for i in range(first, first + 12):
            x = i * 130 - off
            y = base - noise(seed + i * 1.31 + layer * 17) * amp - cam_y * par
            pts.append((x, y))
        pts.append((W + 300, H))
        canvas.drawPath(poly(pts), vgrad(base - amp, base + 280, [col, mix(col, hor, 0.6)]))
    # mist band
    mist = mix(hor, (255, 255, 255), 0.25)
    for i in range(7):
        x = (i * 240 + t * 16 - cam_x * 0.3) % (W + 600) - 300
        canvas.save()
        canvas.translate(x, 1240 - cam_y * 0.25)
        canvas.scale(1.0, 0.2)
        glow(canvas, 0, 0, 340, mist, 0.30)
        canvas.restore()


def draw_weather(canvas, kind: str, amount: float, t: float, seed: int):
    if amount <= 0.02:
        return
    if kind == "rain":
        paint = stroke(rgb((196, 214, 255), 0.42 * amount), 2.6)
        for i in range(int(190 * amount)):
            sp = 1500 + noise(i) * 700
            x = (noise(seed + i) * (W + 500) - t * sp * 0.27) % (W + 500) - 200
            y = (noise(seed + i * 2.3) * H + t * sp) % H
            canvas.drawLine(x, y, x - 14, y + 52, paint)
    elif kind == "snow":
        for i in range(int(130 * amount)):
            x = (noise(seed + i) * W + math.sin(t * 1.3 + i) * 34 + t * 30) % W
            y = (noise(seed + i * 2.3) * H + t * (90 + noise(i) * 120)) % H
            r = 2 + noise(i * 5) * 5
            canvas.drawCircle(x, y, r, fill(rgb((250, 252, 255), 0.85 * amount), 1.2))
    elif kind == "wind":
        for i in range(int(34 * amount)):
            x = (noise(seed + i) * (W + 700) + t * (650 + noise(i) * 500)) % (W + 700) - 350
            y = 180 + noise(seed + i * 4) * 1150 + math.sin(t * 3 + i) * 16
            canvas.drawLine(x, y, x + 90 + noise(i) * 110, y - 4, stroke(rgb((230, 236, 255), 0.22 * amount), 2.5))
            if i % 3 == 0:
                canvas.save()
                canvas.translate(x, y + 30)
                canvas.rotate((t * 320 + i * 40) % 360)
                canvas.drawOval(ltrb(-12, -6, 12, 6), fill(rgb((150, 176, 96), 0.85 * amount)))
                canvas.restore()
    elif kind in ("embers", "motes"):
        col = (255, 176, 92) if kind == "embers" else (255, 240, 190)
        for i in range(int(70 * amount)):
            x = (noise(seed + i) * W + math.sin(t * 0.9 + i) * 50) % W
            y = H - (noise(seed + i * 2.9) * H + t * (50 + noise(i) * 90)) % H
            a = amount * (0.35 + 0.5 * abs(math.sin(t * 2 + i)))
            glow(canvas, x, y, 14, col, a * 0.7)
            canvas.drawCircle(x, y, 2.6, fill(rgb(col, a)))
    elif kind == "fog":
        for i in range(12):
            x = (noise(seed + i) * (W + 900) + t * (24 + i * 3)) % (W + 900) - 450
            y = 650 + noise(i * 7) * 900
            canvas.save()
            canvas.translate(x, y)
            canvas.scale(1.0, 0.24)
            glow(canvas, 0, 0, 430, (214, 218, 240), 0.14 * amount)
            canvas.restore()
