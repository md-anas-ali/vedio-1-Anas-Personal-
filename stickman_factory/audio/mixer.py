import math
import struct
import subprocess
import wave
from pathlib import Path


def synth_bed_wav(wav_path: Path, duration_s: float, sample_rate: int = 44100) -> None:
    wav_path.parent.mkdir(parents=True, exist_ok=True)
    n_samples = int(duration_s * sample_rate)
    with wave.open(str(wav_path), "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for i in range(n_samples):
            t = i / sample_rate
            pulse = 0.25 if (int(t * 2) % 2 == 0) else 0.1
            val = pulse * math.sin(2 * math.pi * 65.0 * t) * math.exp(-((t * 2) % 1.0) * 2.5)
            sample = max(-32767, min(32767, int(val * 32767)))
            frames.extend(struct.pack("<h", sample))
        wf.writeframes(bytes(frames))


def encode_segment(frames_dir: Path, out_mp4: Path, fps: int = 30) -> None:
    tmp = out_mp4.with_name("tmp_" + out_mp4.name)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps),
                    "-i", str(frames_dir / "frame_%05d.png"),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(tmp)], check=True)
    tmp.replace(out_mp4)  # a half-written segment never looks finished


def join_video(segments: list, wav_path: Path, out_mp4: Path) -> None:
    listing = out_mp4.parent / "segments.txt"
    listing.write_text("".join(f"file '{p.resolve()}'\n" for p in segments))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(listing),
                    "-i", str(wav_path), "-c:v", "copy", "-c:a", "aac", "-b:a", "128k",
                    "-shortest", str(out_mp4)], check=True)
