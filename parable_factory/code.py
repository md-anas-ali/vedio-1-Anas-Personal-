"""Step 3: each scene's frames become a Python file, and running that file makes the scene video. No AI.

The file holds the exact image bytes and the ffmpeg motion (slow zoom, cross-fade), so it runs on its own.
"""
from __future__ import annotations

import base64
import json
import subprocess
import sys
from pathlib import Path

from .assemble import FPS, motion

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


def build(frames: list[Path], seconds: float, zoom_in: bool) -> str:
    graph, last = motion(len(frames), seconds, zoom_in)
    images = [base64.b64encode(f.read_bytes()).decode() for f in frames]
    head = {"IMAGES": images, "GRAPH": ";".join(graph), "LAST": f"[{last}]",
            "TOTAL": round(seconds * FPS), "FPS": FPS}
    return "".join(f"{k} = {v!r}\n" for k, v in head.items()) + PLAYER


def make(plan_dir: Path) -> None:
    plan = json.loads((plan_dir / "plan.json").read_text(encoding="utf-8"))
    work = plan_dir / "work"
    work.mkdir(exist_ok=True)
    for i, scene in enumerate(plan["scenes"]):
        frames = [plan_dir / "frames" / f"s{i:02d}_{j}.png" for j in range(len(scene["shots"]))]
        code, video = work / f"scene{i:02d}.py", work / f"anim{i:02d}.mp4"
        code.write_text(build(frames, scene["seconds"], i % 2 == 0), encoding="utf-8")
        subprocess.run([sys.executable, str(code), str(video)], check=True)
        print(f"scene {i}: made from code", flush=True)
