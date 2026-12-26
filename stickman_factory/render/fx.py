"""Optional animation-quality add-ons. quality="high" turns them on; missing software is simply skipped."""
from __future__ import annotations

import importlib.util
import math

import numpy as np
import skia

from .draw import OUTLINE, fill, ltrb, noise, rgb, stroke


def available() -> dict:
    return {"pymunk": importlib.util.find_spec("pymunk") is not None,
            "opencv": importlib.util.find_spec("cv2") is not None}


class FollowThrough:
    """Damped springs on hands and head tilt, so they overshoot and settle instead of stopping dead. Built in."""

    def __init__(self, stiffness=26.0, damping=0.62):
        self.k, self.z, self.state = stiffness, damping, {}

    def apply(self, pose: dict, dt: float) -> dict:
        out = dict(pose)
        for key in ("hl", "hr", "head"):
            target = np.atleast_1d(np.array(pose[key], dtype=float))
            x, v = self.state.get(key, (target.copy(), np.zeros_like(target)))
            for _ in range(4):
                v = v + (self.k ** 2 * (target - x) - 2 * self.z * self.k * v) * dt / 4
                x = x + v * dt / 4
            self.state[key] = (x, v)
            out[key] = tuple(x) if len(x) > 1 else float(x[0])
        return out


class Debris:
    """Rigid-body chips, bricks and confetti simulated with pymunk. Deterministic for a given seed."""

    def __init__(self, seed: int):
        import pymunk

        self.pm, self.seed, self.bursts, self.count = pymunk, seed, [], 0

    def burst(self, x, y, floor, n, color, speed, size, direction=-math.pi / 2, spread=2.4, gravity=1500, life=2.2):
        pm = self.pm
        space = pm.Space()
        space.gravity = (0, gravity)
        if floor is not None:
            ground = pm.Segment(space.static_body, (x - 900, floor[0]), (x + 900, floor[1]), 4)
            ground.elasticity, ground.friction = 0.3, 0.8
            space.add(ground)
        parts = []
        for i in range(n):
            self.count += 1
            r = size * (0.6 + noise(self.seed + self.count * 3.7))
            body = pm.Body()
            body.position = (x + (noise(self.count * 1.9) - .5) * 40, y + (noise(self.count * 2.3) - .5) * 40)
            angle = direction + (noise(self.seed + self.count) - .5) * spread
            v = speed * (0.4 + noise(self.count * 5.1))
            body.velocity = (math.cos(angle) * v, math.sin(angle) * v)
            body.angular_velocity = (noise(self.count * 7.3) - .5) * 18
            shape = pm.Poly(body, [(-r, -r * .5), (r * .7, -r * .8), (r, r * .5), (-r * .6, r * .8)])
            shape.mass, shape.elasticity, shape.friction = 1.0, 0.35, 0.7
            space.add(body, shape)
            parts.append((body, shape, color[i % len(color)]))
        self.bursts.append({"space": space, "parts": parts, "age": 0.0, "life": life})

    def step(self, dt):
        for b in self.bursts:
            for _ in range(3):
                b["space"].step(dt / 3)
            b["age"] += dt
        self.bursts = [b for b in self.bursts if b["age"] < b["life"]]

    def draw(self, canvas):
        for b in self.bursts:
            alpha = min(1.0, (b["life"] - b["age"]) * 2.5)
            for body, shape, color in b["parts"]:
                pts = [body.local_to_world(v) for v in shape.get_vertices()]
                path = skia.Path()
                path.moveTo(pts[0].x, pts[0].y)
                for p in pts[1:]:
                    path.lineTo(p.x, p.y)
                path.close()
                canvas.drawPath(path, fill(rgb(color, alpha)))
                canvas.drawPath(path, stroke(rgb((26, 21, 38), alpha), 3))


def bloom(surface: skia.Surface, buf: np.ndarray, info: skia.ImageInfo, strength=0.55):
    """OpenCV glow around bright areas (sun, lamps, crystals)."""
    import cv2

    surface.readPixels(info, buf, buf.shape[1] * 4, 0, 0)
    small = cv2.resize(buf[..., :3], (buf.shape[1] // 4, buf.shape[0] // 4), interpolation=cv2.INTER_AREA)
    bright = np.clip((small.astype(np.float32) - 190) * 2.4, 0, 255)
    halo = cv2.GaussianBlur(bright, (0, 0), 9) * strength
    halo = cv2.resize(np.clip(halo, 0, 255).astype(np.uint8), (buf.shape[1], buf.shape[0]))
    lit = 255 - cv2.multiply(255 - buf[..., :3], 255 - halo, scale=1 / 255)  # screen blend
    out = buf.copy()
    out[..., :3] = lit
    surface.writePixels(skia.Pixmap(info, out, buf.shape[1] * 4), 0, 0)
