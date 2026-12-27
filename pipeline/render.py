"""scene.json + timing.json -> frames (Skia) -> FFmpeg -> video.mp4. Music ducks while the voice speaks."""
from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path

import skia

from . import draw
from .scene import H, W, load
from .stage import FPS, Stage

MIX = ("[1:a]aresample=48000,asplit=2[v][key];"
       "[2:a]aresample=48000,volume=0.35,atrim=0:{d},afade=t=in:d=1,afade=t=out:st={f}:d=2[m];"
       "[m][key]sidechaincompress=threshold=0.02:ratio=8:attack=20:release=400[duck];"
       "[v][duck]amix=inputs=2:normalize=0:duration=first,loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[a]")


def chunks(words: list, size: int = 3) -> list:
    out, group = [], []
    for w in words:
        group.append(w)
        if len(group) == size or w["w"][-1] in ".,!?;:":
            out.append(group)
            group = []
    return out + ([group] if group else [])


def on_screen(canvas, x: float, y: float) -> tuple:
    p = canvas.getTotalMatrix().mapXY(x, y)
    return p.x(), p.y()


def frame(canvas, stage: Stage, spec: dict, words: list, index: int, title: str, clock: float) -> None:
    t = stage.t
    sky = spec["sky"]
    backing = sky[len(sky) // 2]  # the sky color behind the actors
    draw.draw_sky(canvas, sky)
    weather = spec.get("weather") or []
    for w in weather:  # the far sky sits behind the world
        if w["type"] in ("stars", "clouds"):
            draw.draw_weather(canvas, w, clock, index)

    cx, cy, zoom = stage.camera
    shake = stage.shake
    cx += 22 * shake * math.sin(t * 47)
    cy += 22 * shake * math.cos(t * 59)
    glows: list = []

    def camera(depth: float) -> None:
        canvas.translate(W / 2, H / 2)
        z = 1 + (zoom - 1) * min(1.0, depth)
        canvas.scale(z, z)
        canvas.translate(-(W / 2 + (cx - W / 2) * depth), -(H / 2 + (cy - H / 2) * depth))

    ground = spec.get("ground", {"color": "#5b8c5a"})
    behind = [b for b in stage.backdrop if not b.front and (b.depth < 1 or not ground)]
    for item in sorted(behind, key=lambda b: b.depth):
        canvas.save()
        camera(item.depth)
        draw.draw_item(canvas, item, clock, glows)
        canvas.restore()

    speaking = 0.0
    for w in words:
        if w["s"] <= t < w["e"]:
            speaking = abs(math.sin((t - w["s"]) * 18))
    heads = []
    canvas.save()
    camera(1.0)
    if ground:
        y = stage.floor
        canvas.drawRect(skia.Rect.MakeLTRB(-1500, y, 2600, 3000), draw.fill_paint(ground.get("color") or "#5b8c5a"))
        if ground.get("edge"):
            canvas.drawLine(-1500, y, 2600, y, draw.line_paint(ground["edge"], 12))
    for item in stage.backdrop:  # depth 1 and more stands on the ground, not behind it
        if ground and not item.front and item.depth >= 1:
            draw.draw_item(canvas, item, clock, glows)
    loose = [i for i in stage.items.values() if not i.holder]
    for item in loose:
        if not item.front:
            draw.draw_item(canvas, item, clock, glows)
    for n, a in enumerate(stage.actors.values()):
        draw.draw_actor(canvas, a, t, backing, speaking if n == 0 else 0.0, glows)
        if a.holding:
            draw.draw_item(canvas, a.holding, clock, glows)
        if a.bubble and a.visible:
            lift = (a.pose["hip"] + (420 if abs(a.pose["roll"]) < 40 else 200)) * a.scale
            heads.append((a.bubble, on_screen(canvas, a.x, a.y - lift)))
    for item in loose:
        if item.front:
            draw.draw_item(canvas, item, clock, glows)
    canvas.restore()

    for item in (b for b in stage.backdrop if b.front):
        canvas.save()
        camera(item.depth)
        draw.draw_item(canvas, item, clock, glows)
        canvas.restore()

    if spec.get("darkness"):
        canvas.drawRect(skia.Rect.MakeWH(W, H), draw.fill_paint("#050818", spec["darkness"]))
        for matrix, again in glows:  # lights shine through the dark
            canvas.save()
            canvas.setMatrix(matrix)
            again(canvas)
            canvas.restore()
    for w in weather:
        if w["type"] not in ("stars", "clouds"):
            draw.draw_weather(canvas, w, clock, index)

    for fx in stage.effects:
        u = fx["age"] / fx["dur"]
        if fx["kind"] == "flash":
            canvas.drawRect(skia.Rect.MakeWH(W, H), draw.fill_paint(fx["color"] or "#ffffff", 0.8 * (1 - u)))
        elif fx["kind"] == "burst":  # world position
            canvas.save()
            camera(1.0)
            for i in range(14):
                a = i * math.tau / 14
                r0, r1 = 40 + 190 * u, 75 + 250 * u
                canvas.drawLine(fx["x"] + r0 * math.cos(a), fx["y"] + r0 * math.sin(a),
                                fx["x"] + r1 * math.cos(a), fx["y"] + r1 * math.sin(a),
                                draw.line_paint(fx["color"] or "#ffd23f", 14, 1 - u))
            canvas.restore()
        else:
            pop = min(1.0, fx["age"] * 6)
            font = skia.Font(draw.FACE, 96)
            fit = min(1.0, (W - 100) / max(1.0, font.measureText(fx["text"].upper())))
            draw.text(canvas, fx["text"].upper(), W / 2, 390, 96 * fit * (0.6 + 0.4 * pop),
                      fx["color"] or "#ff5a5f", "#ffffff", 16, min(1.0, (1 - u) * 4))
    for (value, kind, _, age), (x, y) in heads:
        draw.bubble(canvas, value, kind, x, y, age)

    groups = chunks(words)
    current = None
    for i, g in enumerate(groups):
        if i == 0 or g[0]["s"] <= t:
            current = g
    if current:
        draw.caption(canvas, current, t)
    if clock < 2.6:
        font = skia.Font(draw.FACE, 58)
        fit = min(1.0, (W - 100) / max(1.0, font.measureText(title)))
        draw.text(canvas, title, W / 2, 200, 58 * fit, "#ffffff", stroke=12, alpha=min(1.0, (2.6 - clock) * 3))


def frames(data: dict, timing: dict):
    """Yield (frame number, RGBA bytes) for the whole video."""
    surface = skia.Surface(W, H)
    n = 0
    for i, (spec, t) in enumerate(zip(data["scenes"], timing["scenes"])):
        stage = Stage(spec, data, t["words"], t["duration"])
        how = spec.get("transition", "fade")
        for k in range(round(t["duration"] * FPS)):
            stage.step()
            with surface as canvas:
                frame(canvas, stage, spec, t["words"], i, data["title"], n / FPS)
                if i and k < 7 and how != "cut":
                    left = 1 - k / 7
                    rect = skia.Rect.MakeWH(W, H) if how == "fade" else skia.Rect.MakeWH(W * left, H)
                    canvas.drawRect(rect, draw.fill_paint("#000000", left if how == "fade" else 1.0))
            yield n, surface.makeImageSnapshot().tobytes()
            n += 1


def make(out: Path) -> None:
    data = load((out / "scene.json").read_text(encoding="utf-8"))
    timing = json.loads((out / "timing.json").read_text(encoding="utf-8"))
    duration = timing["duration"]
    info = skia.Surface(2, 2).imageInfo()
    pix = "bgra" if info.colorType() == skia.kBGRA_8888_ColorType else "rgba"
    encoder = subprocess.Popen(
        ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", pix, "-s", f"{W}x{H}", "-r", str(FPS),
         "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
         str(out / "silent.mp4")], stdin=subprocess.PIPE)
    try:
        for n, raw in frames(data, timing):
            encoder.stdin.write(raw)
            if n % 300 == 0:
                print(f"frame {n}/{round(duration * FPS)}", flush=True)
    finally:
        encoder.stdin.close()
    if encoder.wait():
        raise SystemExit("FFmpeg could not write the picture")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", out / "silent.mp4", "-i", out / "voice.wav",
                    "-stream_loop", "-1", "-i", out / "music.wav", "-filter_complex",
                    MIX.format(d=duration, f=max(0, duration - 2)), "-map", "0:v", "-map", "[a]", "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "192k", "-t", str(duration), "-movflags", "+faststart",
                    out / "video.mp4"], check=True)
