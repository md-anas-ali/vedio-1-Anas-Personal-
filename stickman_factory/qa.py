"""Technical quality gate on the finished MP4."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path


def _run(args):
    return subprocess.run(args, capture_output=True, text=True, check=True)


def check(mp4: Path, story: dict) -> dict:
    info = json.loads(_run(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(mp4)]).stdout)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    dur = float(info["format"]["duration"])
    log = _run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(mp4), "-vf", "blackdetect=d=0.5:pix_th=0.06,freezedetect=n=-60dB:d=2.5",
                "-af", "ebur128=peak=true", "-f", "null", "-"]).stderr
    summary = log[log.rfind("Summary:"):]
    lufs = float(re.search(r"I:\s+(-?[\d.]+) LUFS", summary).group(1))
    peak = float(re.search(r"Peak:\s+(-?[\d.]+|-inf) dBFS", summary).group(1))
    checks = {
        "size_1080x1920": (v["width"], v["height"]) == (1080, 1920),
        "fps_30": v["r_frame_rate"] == "30/1",
        "duration_14_75s": 14 <= dur <= 75,
        "has_audio": a is not None,
        "av_in_sync": a is not None and abs(float(a["duration"]) - float(v["duration"])) < 0.15,
        "loudness_-16_to_-12": -16 <= lufs <= -12,
        "true_peak_ok": peak <= -0.5,
        "no_black_section": "black_start" not in log,
        "no_frozen_section": "freeze_start" not in log,
        "voice_fits_scene": all(b.get("voice_dur", 0) + 0.3 <= b["end"] - b["start"] for b in story["beats"]),
    }
    sheet = mp4.parent / "contact_sheet.jpg"
    _run(["ffmpeg", "-y", "-v", "error", "-i", str(mp4), "-vf", f"fps=18/{dur},scale=270:480,tile=6x3", "-frames:v", "1", "-q:v", "3", str(sheet)])
    return {"passed": all(checks.values()), "checks": checks, "duration_s": round(dur, 2), "lufs": lufs, "true_peak_db": peak}
