from pathlib import Path
from PIL import Image


def evaluate_output(frames_dir: Path, mp4_path: Path, min_frames: int = 30) -> dict:
    frames = sorted(frames_dir.glob("frame_*.png"))
    reasons = []
    if len(frames) < min_frames:
        reasons.append(f"too_few_frames:{len(frames)}")
    if not mp4_path.exists() or mp4_path.stat().st_size == 0:
        reasons.append("missing_or_empty_mp4")
    if frames:
        sample = Image.open(frames[len(frames) // 2]).convert("RGB")
        px = list(sample.getdata())[::250]
        avg_luma = sum(0.299 * r + 0.587 * g + 0.114 * b for r, g, b in px) / max(len(px), 1)
        if avg_luma < 4.0:
            reasons.append("frame_too_dark")
    return {"passed": len(reasons) == 0, "frame_count": len(frames), "reasons": reasons}
