"""Frames + song or narration -> 1080x1920 MP4: slow camera moves, cross-fades, exact text laid over by code."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .frames import frame_paths

W, H, FPS = 1080, 1920, 30
FADE = 0.4
FONTS = ["/usr/share/fonts/truetype/noto/NotoSansBengali-Bold.ttf", "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
         "C:/Windows/Fonts/NirmalaB.ttf", "C:/Windows/Fonts/Nirmala.ttc",
         "/System/Library/Fonts/Supplemental/Bangla Sangam MN.ttc"]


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


def motion(n: int, seconds: float, spec: dict) -> tuple[list[str], str]:
    """ffmpeg filters for n consecutive frames: hold each, blend into the next, one camera move over all of them."""
    total = round(seconds * FPS)
    weights = spec["holds"]
    marks = [round(total * sum(weights[:i]) / sum(weights)) for i in range(n + 1)]
    holds = [b - a for a, b in zip(marks, marks[1:])]
    fade = min(round(spec["fade"] * FPS), min(holds) // 2) if n > 1 else 0
    graph = []
    for i, hold in enumerate(holds):
        count = hold + (fade if i < n - 1 else 0)
        graph.append(f"[{i}:v]scale=2160:3840:force_original_aspect_ratio=increase:flags=lanczos,crop=2160:3840,format=yuv420p,"
                     f"setsar=1,loop=loop={count - 1}:size=1,setpts=N/{FPS}/TB,fps={FPS},settb=AVTB[v{i}]")
    last = "v0"
    if fade:
        for i in range(1, n):
            graph.append(f"[{last}][v{i}]xfade=transition=fade:duration={fade / FPS}:offset={marks[i] / FPS}[x{i}]")
            last = f"x{i}"
    elif n > 1:
        graph.append("".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[joined]")
        last = "joined"
    start, end = spec["zoom"]
    x, y = spec["focus"]
    graph.append(f"[{last}]zoompan=z='{start}+({end - start})*on/{total}':x='(iw-iw/zoom)*{x}':"
                 f"y='(ih-ih/zoom)*{y}':d=1:s={W}x{H}:fps={FPS},format=yuv420p[moved]")
    return graph, "moved"


def default_spec(n: int, zoom_in: bool) -> dict:
    return {"holds": [1] * n, "fade": 0.1, "zoom": [1.0, 1.06] if zoom_in else [1.06, 1.0], "focus": [0.5, 0.5]}


def clip(frames: list[Path], text: Path, seconds: float, zoom_in: bool, out: Path) -> None:
    """Exactly round(seconds*FPS) frames, with the text laid on top."""
    args = [x for f in frames for x in ("-i", f)]
    graph, last = motion(len(frames), seconds, default_spec(len(frames), zoom_in))
    graph.append(f"[{last}][{len(frames)}:v]overlay=0:0,format=yuv420p[out]")
    ff(*args, "-i", text, "-filter_complex", ";".join(graph), "-map", "[out]", "-frames:v", round(seconds * FPS),
       "-r", FPS, "-c:v", "libx264", "-preset", "slow", "-crf", "17", out)


def lay_text(video: Path, text: Path, seconds: float, out: Path) -> None:
    ff("-i", video, "-i", text, "-filter_complex", "[0:v][1:v]overlay=0:0,format=yuv420p[out]", "-map", "[out]",
       "-frames:v", round(seconds * FPS), "-r", FPS, "-c:v", "libx264", "-preset", "slow", "-crf", "17", out)


def make(plan_dir: Path) -> Path:
    plan = json.loads((plan_dir / "plan.json").read_text(encoding="utf-8"))
    work = plan_dir / "work"
    work.mkdir(exist_ok=True)
    clips = []
    for i, s in enumerate(plan["scenes"]):
        frames = frame_paths(plan_dir, i, s)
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
