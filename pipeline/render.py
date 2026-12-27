"""Silent picture by HyperFrames, then FFmpeg adds voice and music (music ducks while the voice speaks)."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from .compose import compose

ROOT = Path(__file__).resolve().parents[1]

MIX = ("[1:a]aresample=48000,asplit=2[v][key];"
       "[2:a]aresample=48000,volume=0.35,atrim=0:{d},afade=t=in:d=1,afade=t=out:st={f}:d=2[m];"
       "[m][key]sidechaincompress=threshold=0.02:ratio=8:attack=20:release=400[duck];"
       "[v][duck]amix=inputs=2:normalize=0:duration=first,loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[a]")


def make(out: Path) -> None:
    project = out / "hf"
    project.mkdir(exist_ok=True)
    duration = compose(out, project / "index.html")
    cli = ROOT / "node_modules/.bin/hyperframes"
    env = {**os.environ, "HYPERFRAMES_NO_TELEMETRY": "1", "DO_NOT_TRACK": "1"}
    subprocess.run([cli, "lint", project], check=True, env=env)
    subprocess.run([cli, "render", project, "--output", (out / "silent.mp4").resolve(), "--fps", "30",
                    "--quality", "standard"], check=True, env=env)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", out / "silent.mp4", "-i", out / "voice.wav",
                    "-stream_loop", "-1", "-i", out / "music.wav", "-filter_complex",
                    MIX.format(d=duration, f=max(0, duration - 2)), "-map", "0:v", "-map", "[a]", "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "192k", "-t", str(duration), "-movflags", "+faststart",
                    out / "video.mp4"], check=True)
