import subprocess
from pathlib import Path

from PIL import Image


def evaluate_output(mp4_path: Path, duration_s: float) -> dict:
    if not mp4_path.exists() or mp4_path.stat().st_size == 0:
        return {"passed": False, "reasons": ["missing_or_empty_mp4"]}
    shot = mp4_path.parent / "qa_frame.png"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(duration_s / 2), "-i", str(mp4_path),
                    "-frames:v", "1", str(shot)], check=True)
    px = list(Image.open(shot).convert("L").getdata())[::250]
    reasons = ["frame_too_dark"] if sum(px) / max(len(px), 1) < 4.0 else []
    return {"passed": not reasons, "reasons": reasons}
