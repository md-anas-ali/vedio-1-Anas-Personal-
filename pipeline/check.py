"""Fail the run if the MP4 is not what was asked for, and save a sheet of frames to look at."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path


def make(out: Path) -> None:
    video = out / "video.mp4"
    info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", video],
                                     check=True, capture_output=True, text=True).stdout)
    streams = {s["codec_type"]: s for s in info["streams"]}
    seconds = float(info["format"]["duration"])
    want = json.loads((out / "timing.json").read_text())
    problems = []
    v = streams.get("video", {})
    if (v.get("width"), v.get("height"), v.get("r_frame_rate")) != (1080, 1920, "30/1"):
        problems.append(f"video is {v.get('width')}x{v.get('height')} {v.get('r_frame_rate')}")
    if "audio" not in streams:
        problems.append("no audio")
    if abs(seconds - want["duration"]) > 0.5:
        problems.append(f"length {seconds:.1f}s, expected {want['duration']:.1f}s")
    shots = []  # one frame from each scene
    for i, scene in enumerate(want["scenes"]):
        at = f"{scene['start'] + scene['duration'] * 0.7:.2f}"
        shot = out / f"shot{i:02d}.jpg"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", at, "-i", video, "-frames:v", "1",
                        "-vf", "scale=270:480", shot], check=True)
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", shot, "-vf", "format=gray", "-f", "rawvideo", "-"],
                             check=True, capture_output=True).stdout
        if not raw or max(raw) - min(raw) < 40:
            problems.append(f"scene {i + 1} looks blank")
        shots.append(shot)
    inputs = [x for s in shots for x in ("-i", s)]
    layout = "|".join(f"{(i % 4) * 270}_{(i // 4) * 480}" for i in range(len(shots)))
    subprocess.run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex",
                    f"xstack=inputs={len(shots)}:layout={layout}:fill=black", out / "frames.jpg"], check=True)
    for s in shots:
        s.unlink()
    if problems:
        raise SystemExit("Check failed: " + "; ".join(problems))
    print(f"OK: {seconds:.1f}s 1080x1920 30fps")
