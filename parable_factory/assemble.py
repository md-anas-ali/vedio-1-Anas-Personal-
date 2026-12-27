"""Frames + song or narration -> 1080x1920 MP4: slow camera moves, cross-fades, exact text laid over by code."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 30
FADE = 0.4
FONTS = ["/usr/share/fonts/truetype/noto/NotoSansBengali-Bold.ttf", "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]


def ff(*args) -> None:
    subprocess.run(["ffmpeg", "-y", "-v", "error", *map(str, args)], check=True)


def font(text: str, size: int):
    bangla = any("\u0980" <= c <= "\u09ff" for c in text)
    for f in FONTS if bangla else FONTS[1:] + FONTS[:1]:
        if Path(f).exists():
            return ImageFont.truetype(f, size)
    return ImageFont.load_default(size)


def overlay(scene: dict, path: Path) -> None:
    img = Image.new("RGBA", (W, H))
    d = ImageDraw.Draw(img)

    def put(text, x, y, size):
        f = font(text, size)
        while size > 24 and d.textlength(text, font=f) > W - 120:
            size -= 4
            f = font(text, size)
        half = d.textlength(text, font=f) / 2
        x = min(W - 30 - half, max(30 + half, x))
        d.text((x, y), text, font=f, anchor="mm", fill="white", stroke_width=max(3, size // 12), stroke_fill="#1c1c2e")

    if scene["label"]:
        put(scene["label"], W / 2, 260, 80)
    for t in scene["tags"]:
        put(t["text"], t["x"] * W, t["y"] * H, 44)
    words, lines = scene["narration"].split(), [""]
    for w in words:
        trial = f"{lines[-1]} {w}".strip()
        if lines[-1] and d.textlength(trial, font=font(trial, 48)) > W - 140:
            lines.append(w)
        else:
            lines[-1] = trial
    for n, line in enumerate(x for x in lines if x):
        put(line, W / 2, 1560 + n * 68, 48)
    img.save(path)


def motion(n: int, seconds: float, zoom_in: bool) -> tuple[list[str], str]:
    """ffmpeg filters for n still inputs: they share the time, zoom slowly and cross-fade."""
    total = round(seconds * FPS)
    fade = round(min(FADE, seconds / n / 2) * FPS) if n > 1 else 0
    each = (total + fade * (n - 1)) // n
    lengths = [each] * (n - 1) + [total + fade * (n - 1) - each * (n - 1)]
    graph = []
    for i, count in enumerate(lengths):
        z = f"1+0.08*on/{count}" if zoom_in else f"1.08-0.08*on/{count}"
        graph.append(f"[{i}:v]scale=2160:3840:force_original_aspect_ratio=increase,crop=2160:3840,"
                     f"zoompan=z='{z}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d={count}:s={W}x{H}:fps={FPS},"
                     f"format=yuv420p,setsar=1,settb=AVTB[v{i}]")
    last, at = "v0", 0
    for i in range(1, n):
        at += lengths[i - 1] - fade
        graph.append(f"[{last}][v{i}]xfade=transition=fade:duration={fade / FPS}:offset={at / FPS}[x{i}]")
        last = f"x{i}"
    return graph, last


def clip(frames: list[Path], text: Path, seconds: float, zoom_in: bool, out: Path) -> None:
    """Exactly round(seconds*FPS) frames, with the text laid on top."""
    args = [x for f in frames for x in ("-i", f)]
    graph, last = motion(len(frames), seconds, zoom_in)
    graph.append(f"[{last}][{len(frames)}:v]overlay=0:0,format=yuv420p[out]")
    ff(*args, "-i", text, "-filter_complex", ";".join(graph), "-map", "[out]", "-frames:v", round(seconds * FPS),
       "-r", FPS, "-c:v", "libx264", "-preset", "medium", "-crf", "19", out)


def lay_text(video: Path, text: Path, seconds: float, out: Path) -> None:
    ff("-i", video, "-i", text, "-filter_complex", "[0:v][1:v]overlay=0:0,format=yuv420p[out]", "-map", "[out]",
       "-frames:v", round(seconds * FPS), "-r", FPS, "-c:v", "libx264", "-preset", "medium", "-crf", "19", out)


def make(plan_dir: Path) -> Path:
    plan = json.loads((plan_dir / "plan.json").read_text(encoding="utf-8"))
    work = plan_dir / "work"
    work.mkdir(exist_ok=True)
    clips = []
    for i, s in enumerate(plan["scenes"]):
        frames = [plan_dir / "frames" / f"s{i:02d}_{j}.png" for j in range(len(s["shots"]))]
        missing = [f.name for f in frames if not f.exists()]
        if missing:
            raise SystemExit(f"missing frames: {missing}")
        for f in frames:
            with Image.open(f) as im:
                im.verify()
        overlay(s, work / f"text{i:02d}.png")
        clips.append(work / f"clip{i:02d}.mp4")
        anim = work / f"anim{i:02d}.mp4"  # made from code
        if anim.exists():
            lay_text(anim, work / f"text{i:02d}.png", s["seconds"], clips[-1])
        else:
            clip(frames, work / f"text{i:02d}.png", s["seconds"], i % 2 == 0, clips[-1])
    (work / "list.txt").write_text("".join(f"file '{c.name}'\n" for c in clips))
    silent = work / "silent.mp4"
    ff("-f", "concat", "-safe", "0", "-i", work / "list.txt", "-c", "copy", silent)
    total = sum(round(s["seconds"] * FPS) for s in plan["scenes"]) / FPS
    if plan.get("song"):
        audio = ["-i", plan_dir / plan["song"]]
        graph = f"[1:a]apad,atrim=0:{total},afade=t=out:st={max(0, total - 2)}:d=2[a]"
    else:
        audio, parts, at = [], [], 0.0
        for i, s in enumerate(plan["scenes"]):
            audio += ["-i", plan_dir / s["voice"]]
            ms = round(at * 1000) + 200
            parts.append(f"[{i + 1}:a]aresample=48000,adelay={ms}:all=1[a{i}]")
            at += s["seconds"]
        graph = ";".join(parts) + ";" + "".join(f"[a{i}]" for i in range(len(parts)))
        graph += f"amix=inputs={len(parts)}:normalize=0,apad,atrim=0:{total}[a]"
    final = plan_dir / "final.mp4"
    ff("-i", silent, *audio, "-filter_complex", graph, "-map", "0:v", "-map", "[a]", "-c:v", "copy",
       "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", "-t", total, final)
    return final
