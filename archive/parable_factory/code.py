"""Step 3: frames -> code (this tool) -> video, with a chat model directing the motion.

The tool writes a Python file holding the exact frame bytes. The chat model looks at the frames and chooses
timing, blending and camera move. Its answer is numbers only, so no model-written code is ever executed.
"""
from __future__ import annotations

import base64
import io
import json
import subprocess
import sys
from pathlib import Path

from PIL import Image

from . import llm
from .assemble import FPS, default_spec, motion
from .frames import frame_paths

PROMPT = """The attached images are {n} consecutive frames of ONE cartoon scene, in order. The scene lasts {seconds} s.
Narration: {narration}
Direct how they play. Reply with JSON only:
{{"holds": [{n} numbers from 0.5 to 3, relative time on screen for each frame],
"fade": seconds of blending between frames, 0 to 0.3,
"zoom": [start, end], each from 1.0 to 1.15,
"focus": [x, y] from 0 to 1, the point the camera moves toward}}"""

PLAYER = """
import base64, subprocess, sys, tempfile
from pathlib import Path

with tempfile.TemporaryDirectory() as tmp:
    args = []
    for i, data in enumerate(IMAGES):
        path = Path(tmp) / f"{i}.png"
        path.write_bytes(base64.b64decode(data))
        args += ["-i", str(path)]
    subprocess.run(["ffmpeg", "-y", "-v", "error", *args, "-filter_complex", GRAPH, "-map", LAST,
                    "-frames:v", str(TOTAL), "-r", str(FPS), "-c:v", "libx264", "-crf", "17",
                    sys.argv[1] if len(sys.argv) > 1 else "scene.mp4"], check=True)
"""


def valid(data: dict, n: int) -> dict:
    def clamp(v, low, high):
        return min(high, max(low, float(v)))

    if len(data["holds"]) != n or len(data["zoom"]) != 2 or len(data["focus"]) != 2:
        raise ValueError("wrong list length")
    return {"holds": [clamp(v, 0.5, 3) for v in data["holds"]], "fade": clamp(data["fade"], 0, 0.3),
            "zoom": [clamp(v, 1, 1.15) for v in data["zoom"]], "focus": [clamp(v, 0, 1) for v in data["focus"]]}


def thumb(path: Path) -> bytes:
    buf = io.BytesIO()
    with Image.open(path) as im:
        small = im.convert("RGB")
        small.thumbnail((360, 640))
        small.save(buf, "JPEG", quality=85)
    return buf.getvalue()


def build(frames: list[Path], seconds: float, spec: dict) -> str:
    graph, last = motion(len(frames), seconds, spec)
    images = [base64.b64encode(f.read_bytes()).decode() for f in frames]
    head = {"IMAGES": images, "GRAPH": ";".join(graph), "LAST": f"[{last}]",
            "TOTAL": round(seconds * FPS), "FPS": FPS}
    return "".join(f"{k} = {v!r}\n" for k, v in head.items()) + PLAYER


def make(plan_dir: Path) -> None:
    plan = json.loads((plan_dir / "plan.json").read_text(encoding="utf-8"))
    work = plan_dir / "work"
    work.mkdir(exist_ok=True)
    for i, scene in enumerate(plan["scenes"]):
        frames = frame_paths(plan_dir, i, scene)
        n, seconds = len(frames), scene["seconds"]
        try:
            spec = llm.ask(PROMPT.format(n=n, seconds=seconds, narration=scene["narration"]),
                           lambda d: valid(d, n), images=[thumb(f) for f in frames])
            print(f"scene {i}: motion from chat model", flush=True)
        except (SystemExit, Exception) as exc:
            spec = default_spec(n, i % 2 == 0)
            print(f"scene {i}: chat model failed, even timing used: {str(exc)[:300]}", flush=True)
        code, video = work / f"scene{i:02d}.py", work / f"anim{i:02d}.mp4"
        code.write_text(build(frames, seconds, spec), encoding="utf-8")
        subprocess.run([sys.executable, str(code), str(video)], check=True)
