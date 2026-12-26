"""Turns a timed story into frames: camera, pose blending, lighting, captions. Frames go straight to FFmpeg."""
from __future__ import annotations

import colorsys
import math
import subprocess
from pathlib import Path

import numpy as np
import skia

from . import fx, rig
from .draw import ltrb, H, W, fill, glow, lerp, rgb, smooth
from .sky import draw_sky, draw_weather, time_look
from .text import TextCache
from .worlds import WORLDS

SHOTS = {"wide": 0.74, "medium": 1.04, "close": 1.55}
ANCHOR_Y = 1190


class Renderer:
    def __init__(self, story: dict, quality: str = "standard", use_extras: bool = True):
        self.story = story
        high = quality == "high"
        tools = fx.available() if high and use_extras else {"pymunk": False, "opencv": False}
        self.follow = fx.FollowThrough() if high else None
        self.debris = fx.Debris(story["seed"] % 997) if tools["pymunk"] else None
        self.use_bloom = tools["opencv"]
        self.pixels = np.zeros((H, W, 4), dtype=np.uint8)
        self.info = skia.ImageInfo.Make(W, H, skia.kRGBA_8888_ColorType, skia.kPremul_AlphaType)
        self.last_phase = {}
        self.beats = story["beats"]
        self.seed = story["seed"] % 9973
        hue = (story["seed"] % 1000) / 1000
        self.accent = tuple(int(v * 255) for v in colorsys.hsv_to_rgb(hue, 0.62, 1.0))
        shift = colorsys.hsv_to_rgb((hue + 0.3) % 1, 0.6, 1.0)
        self.hue_shift = tuple((v - 0.6) * 24 for v in shift)
        self.world = WORLDS[story["world"]](self.seed, self.accent)
        self.text = TextCache()
        self.cam = None
        self.sky = skia.Surface(W // 2, H // 2)  # soft background: half resolution is 4x cheaper
        self.vignette = skia.Surface(W, H)
        self.vignette.getCanvas().clear(0)
        self.vignette.getCanvas().drawPaint(skia.Paint(Shader=skia.GradientShader.MakeRadial(
            (W / 2, H * 0.48), H * 0.68, [rgb((8, 4, 20), 0.0), rgb((8, 4, 20), 0.55)], [0.5, 1.0])))
        self.vignette = self.vignette.makeImageSnapshot()
        self.duration = self.beats[-1]["end"]

    def _index(self, t):
        for i, b in enumerate(self.beats):
            if t < b["end"]:
                return i
        return len(self.beats) - 1

    def _state(self, t):
        i = self._index(t)
        b = self.beats[i]
        prev = self.beats[i - 1] if i else b
        local = max(0.0, t - b["start"])
        dur = b["end"] - b["start"]
        k = smooth(local / 0.45) if i else 1.0
        u = smooth(min(1.0, local / (dur * 0.92)))
        p = lerp(b["p0"], b["p1"], u)
        if i and abs(prev["p1"] - b["p0"]) > 0.02:  # visible slide back / flashback
            p = lerp(prev["p1"], p, smooth(local / 0.4))
        return i, b, prev, local, k, p

    def _camera(self, b, hero, p, local, action):
        zoom = SHOTS[b["shot"]] * (1.0 + 0.012 * local)
        ix, iy = self.world.interest(p)
        weight = {"wide": 0.55, "medium": 0.3, "close": 0.04}[b["shot"]]
        tx = lerp(hero[0], ix, weight)
        ty = lerp(hero[1] - 150, iy, weight * 0.8)
        return [tx, ty, zoom]

    def frame(self, t: float, surface: skia.Surface, dt: float = 1 / 30):
        canvas = surface.getCanvas()
        i, b, prev, local, k, p = self._state(t)
        action = self.world.actions[b["role"]]
        prev_action = self.world.actions[prev["role"]]
        pose = self.world.adjust_pose(rig.pose(action, local * rig.TEMPO), action)
        if i and local < 0.25:
            old = self.world.adjust_pose(rig.pose(prev_action, (t - prev["start"]) * rig.TEMPO), prev_action)
            merged = rig.blend(old, pose, smooth(local / 0.25))
            if "tool" in pose:
                merged["tool"] = pose["tool"]
            pose = merged

        storm = lerp(prev["storm"], b["storm"], k)
        glory = lerp(prev["glory"], b["glory"], smooth(local / 2.0))
        look = time_look(prev["time"], b["time"], k, self.hue_shift)
        ctx = dict(action=action, role=b["role"], local=local * rig.TEMPO, storm=storm, glory=glory,
                   wind=storm if b["weather"] in ("wind", "rain") else 0.1,
                   snow=1.0 if b["weather"] == "snow" else 0.0, pose=pose)

        x, y, face = self.world.hero(p, action, t)
        if action == "walk" and abs(b["p1"] - b["p0"]) < 0.01:
            pose = self.world.adjust_pose(rig.pose("idle", local * rig.TEMPO), "idle")
            ctx["pose"] = pose
        if self.follow:
            pose = self.follow.apply(pose, dt)
            ctx["pose"] = dict(pose, tool=pose.get("tool", 0.0))
        target = self._camera(b, (x, y), p, local, action)
        if self.cam is None:
            self.cam = target
        ease = 1 - math.exp(-dt * 4.5)
        self.cam = [c + (g - c) * ease for c, g in zip(self.cam, target)]
        cx, cy, zoom = self.cam

        shake = 0.0
        if action == "fall" and local < 0.9:
            shake = (0.9 - local) * 26
        elif action in ("hammer", "dig") and (local * rig.TEMPO * 1.25) % 1.0 > 0.8:
            shake = 7.0
        sx, sy = math.sin(t * 61) * shake, math.cos(t * 47) * shake

        back = self.sky.getCanvas()
        back.save()
        back.scale(0.5, 0.5)
        draw_sky(back, look, t, cx, cy, self.seed, storm)
        back.restore()
        canvas.drawImageRect(self.sky.makeImageSnapshot(), ltrb(0, 0, W, H),
                             skia.SamplingOptions(skia.FilterMode.kLinear))
        canvas.save()
        canvas.translate(W / 2 + sx, ANCHOR_Y + sy)
        canvas.scale(zoom, zoom)
        canvas.translate(-cx, -cy)
        self.world.back(canvas, p, t, ctx)
        x, y, face = self.world.hero(p, action, t)  # again: the sea updates its swell in back()
        ambient = look[5]
        body = tuple(lerp(c, a, 0.13) for c, a in zip((250, 248, 255), ambient))
        if b.get("other"):
            self._other(canvas, b, local, x, y, t)
        if action != "row":
            glow(canvas, x, y + 4, 90, (8, 4, 20), 0.5)
        ctx["hands"] = rig.draw_stickman(canvas, x, y, pose, face, 1.0, body=body, rim=look[3])
        self.world.front(canvas, p, t, ctx)
        if self.debris:
            self._spawn(i, b, action, local, x, y, p)
            self.debris.step(dt)
            self.debris.draw(canvas)
        canvas.restore()

        canvas.save()
        if self.world.name == "dig" and b["weather"] in ("rain", "snow", "wind"):
            canvas.clipRect(ltrb(0, 0, W, ANCHOR_Y + (-520 - cy) * zoom))  # no weather underground
        draw_weather(canvas, b["weather"], storm if b["weather"] in ("rain", "wind") else 0.85, t, self.seed)
        canvas.restore()
        self._grade(canvas, t, b, local, glory)
        if self.use_bloom:
            fx.bloom(surface, self.pixels, self.info)
        self._captions(canvas, b, local)  # after bloom, so text stays crisp

    def _spawn(self, i, b, action, local, x, y, p):
        """Physics bursts tied to what the figure is doing."""
        world = self.world.name

        def floor(cx, cy):
            if world == "sea":
                return None
            if world == "boulder":
                return (self.world._ground(cx - 900), self.world._ground(cx + 900))
            return (cy + 4, cy + 4)

        def once(key, value):
            fresh = self.last_phase.get(key) != value
            self.last_phase[key] = value
            return fresh

        stone = [(122, 104, 150), (96, 82, 124), (150, 128, 170)]
        if action == "fall" and once("fall", i):
            self.debris.burst(x, y - 20, floor(x, y), 14, stone, 620, 11)
        if action in ("hammer", "dig"):
            hit = int(local * rig.TEMPO * 1.25 - 0.8 + 1)
            if hit > 0 and once("hit", (i, hit)):
                hx = self.world.X if world == "wall" else self.world._face(p)
                colors = [(150, 98, 118), (182, 122, 126)] if world == "wall" else [(120, 84, 80), (150, 110, 96)]
                self.debris.burst(hx - 12, y - 130, floor(x, y), 9, colors, 560, 9, direction=math.pi * 1.18, spread=1.5)
        if b["role"] == "triumph" and local > 0.5 and once("win", i):
            party = [self.accent, (255, 232, 170), (244, 242, 255)]
            self.debris.burst(x, y - 260, floor(x, y), 46, party, 820, 7, spread=2.0, gravity=520, life=3.6)

    def _other(self, canvas, b, local, x, y, t):
        """A second figure who gives up, for contrast stories."""
        mode = b["other"]
        ox, face = x - 210, 1
        if mode == "leave":
            ox, face = x - 210 - local * 120, -1
        act = {"work": "idle", "sit": "despair", "leave": "walk", "watch": "think"}[mode]
        rig.draw_stickman(canvas, ox, y, rig.pose(act, t * rig.TEMPO), face, 0.93,
                          body=(154, 150, 176), shade=(112, 108, 140), rim=(190, 190, 215))

    def _grade(self, canvas, t, b, local, glory):
        canvas.drawImage(self.vignette, 0, 0)
        if glory > 0:
            glow(canvas, W * 0.8, H * 0.2, 1000, (255, 208, 140), 0.20 * glory)
        if b["weather"] == "rain" and b["storm"] > 0.6:
            flash = max(0.0, 1 - abs((local % 3.4) - 1.1) * 9)
            if flash > 0:
                canvas.drawColor(rgb((214, 222, 255), flash * 0.5))
        if t < 0.35:
            canvas.drawColor(rgb((0, 0, 0), 1 - t / 0.35))
        if t > self.duration - 0.6:
            canvas.drawColor(rgb((0, 0, 0), (t - (self.duration - 0.6)) / 0.6 * 0.85))

    def _captions(self, canvas, b, local):
        a = smooth(local / 0.15) * smooth((b["end"] - b["start"] - local) / 0.2)
        if b.get("label"):
            self.text.draw(canvas, b["label"], 250, 58, (255, 255, 255), a, spacing_box=True)
        if b.get("line"):
            voice = b.get("voice_dur") or (b["end"] - b["start"]) * 0.65
            self.text.draw_caption(canvas, b["line"], 1520 + (1 - smooth(local / 0.18)) * 24, 66,
                                   self.accent, a, min(1.0, max(0.0, local - 0.15) / voice))
        if b.get("title"):
            self.text.draw(canvas, b["title"], 520, 100, (255, 255, 255), a, max_width=900)


def render_video(story: dict, out: Path, fps: int = 30, quality: str = "standard", use_extras: bool = True) -> None:
    r = Renderer(story, quality, use_extras)
    blur = quality == "high"  # two sub-frames averaged = motion blur (slower)
    total = int(round(r.duration * fps))
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}",
           "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
           "-pix_fmt", "yuv420p", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    surface = skia.Surface(W, H)
    buf = np.zeros((H, W, 4), dtype=np.uint8)
    info = skia.ImageInfo.Make(W, H, skia.kRGBA_8888_ColorType, skia.kPremul_AlphaType)
    try:
        for n in range(total):
            if blur:
                r.frame(n / fps, surface, 0.5 / fps)
                surface.readPixels(info, buf, W * 4, 0, 0)
                first = buf.astype(np.uint16)
                r.frame((n + 0.5) / fps, surface, 0.5 / fps)
                surface.readPixels(info, buf, W * 4, 0, 0)
                buf[:] = ((first + buf) // 2).astype(np.uint8)
            else:
                r.frame(n / fps, surface, 1 / fps)
                surface.readPixels(info, buf, W * 4, 0, 0)
            proc.stdin.write(buf.tobytes())
    finally:
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError("ffmpeg video encode failed")
