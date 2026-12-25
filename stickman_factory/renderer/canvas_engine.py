import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920


def _draw_stickman(draw: ImageDraw.ImageDraw, x: float, y: float, color: str, phase: float, scale: float = 1.0, flip: int = 1):
    head_r = 28 * scale
    draw.ellipse([x - head_r, y - 155 * scale - head_r, x + head_r, y - 155 * scale + head_r], fill=color, outline="#111827", width=4)
    neck = (x, y - 125 * scale)
    hip = (x, y - 62 * scale)
    draw.line([neck, hip], fill=color, width=int(18 * scale))
    swing = math.sin(phase) * 26 * scale * flip
    draw.line([hip, (x - swing, y)], fill=color, width=int(15 * scale))
    draw.line([hip, (x + swing, y)], fill=color, width=int(15 * scale))
    arm_swing = math.cos(phase) * 28 * scale * flip
    draw.line([neck, (x + arm_swing, y - 82 * scale)], fill=color, width=int(13 * scale))


def render_frames(spec: dict, frames_dir: Path, first: int = 0, last: int | None = None) -> int:
    frames_dir.mkdir(parents=True, exist_ok=True)
    fps = int(spec.get("fps", 30))
    duration = float(spec.get("duration_s", 30.0))
    total_frames = int(fps * duration)
    palette = spec["palette"]
    scenes = spec["scenes"]
    archetype = spec["archetype"]
    font = ImageFont.load_default()

    last = total_frames if last is None else min(last, total_frames)
    for f in range(first, last):
        t = f / fps
        img = Image.new("RGB", (W, H), palette["bg_top"])
        draw = ImageDraw.Draw(img)

        # Simple vertical gradient band
        draw.rectangle([0, H // 2, W, H], fill=palette["bg_bottom"])

        active = scenes[-1]
        for sc in scenes:
            if sc["start_s"] <= t < sc["end_s"]:
                active = sc
                break

        # Archetype-specific geometry (no single fixed template)
        if archetype in ("climb", "duel"):
            for i in range(9):
                sx = i * 115
                sy = H - 240 - i * 115
                draw.rectangle([sx, sy, sx + 140, H], fill="#1f2937", outline="#374151", width=3)
            idx = min(8, int((t / max(duration, 0.1)) * 8))
            hx = idx * 115 + 65
            hy = H - 240 - idx * 115
            _draw_stickman(draw, hx, hy, palette["hero"], t * 7.5, scale=1.25, flip=1)
            if idx < 7:
                _draw_stickman(draw, hx + 190, hy - 140, palette["rival"], t * 5.0, scale=1.15, flip=-1)
        elif archetype in ("split_level", "cross_section"):
            mid_y = H // 2
            draw.rectangle([0, mid_y - 18, W, mid_y + 18], fill="#334155")
            px = 160 + ((t / max(duration, 0.1)) * (W - 320))
            _draw_stickman(draw, px, mid_y - 24, palette["hero"], t * 6.5, scale=1.2, flip=1)
            _draw_stickman(draw, W - px + 160, mid_y + 230, palette["rival"], t * 6.0, scale=1.15, flip=-1)
        else:
            gap_y = H // 2 + 120
            draw.rectangle([0, gap_y, 380, H], fill="#334155")
            draw.rectangle([W - 380, gap_y, W, H], fill="#334155")
            draw.line([(380, gap_y + 10), (W - 380, gap_y + 10)], fill=palette["accent"], width=14)
            _draw_stickman(draw, 540, gap_y, palette["hero"], t * 6.0, scale=1.25, flip=1)

        # Header counter & caption
        draw.text((70, 120), active.get("counter", ""), fill=palette["accent"], font=font)
        draw.text((70, 190), active.get("caption", ""), fill="#ffffff", font=font)

        if t >= duration - float(spec.get("end_card", {}).get("hold_s", 2.5)):
            draw.rectangle([90, H // 2 - 140, W - 90, H // 2 + 140], fill="#090d16", outline=palette["accent"], width=5)
            draw.text((160, H // 2), spec.get("end_card", {}).get("text", "KEEP GOING."), fill="#ffffff", font=font)

        img.save(frames_dir / f"frame_{f - first:05d}.png")
    return last - first
