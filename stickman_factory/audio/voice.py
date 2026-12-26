"""Per-line voiceover: edge-tts (neural) first, espeak-ng (robotic) as the offline fallback."""
from __future__ import annotations

import asyncio
import shutil
import subprocess
from pathlib import Path

import numpy as np

SR = 48000
VOICES = {"bn": ["bn-BD-PradeepNeural", "bn-BD-NabanitaNeural"], "en": ["en-US-AndrewNeural", "en-US-AvaNeural"]}


def decode(path: Path) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-af",
                          "silenceremove=start_periods=1:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse",
                          "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"], check=True, capture_output=True).stdout
    return np.frombuffer(raw, np.float32).copy()


def _edge(text, voice, out: Path):
    import edge_tts

    async def run():
        await edge_tts.Communicate(text, voice, rate="+12%").save(str(out))

    asyncio.run(asyncio.wait_for(run(), 60))


def speak(lines: list, lang: str, seed: int, folder: Path, mode: str = "auto") -> tuple[list, str]:
    """Returns (list of mono arrays, engine used). One engine for the whole video."""
    folder.mkdir(parents=True, exist_ok=True)
    if mode in ("auto", "edge"):
        try:
            voice, clips = VOICES[lang][seed % 2], []
            for i, text in enumerate(lines):
                f = folder / f"line{i:02d}.mp3"
                for attempt in range(3):
                    try:
                        _edge(text, voice, f)
                        break
                    except Exception:
                        if attempt == 2:
                            raise
                clips.append(decode(f))
            return clips, f"edge:{voice}"
        except Exception as exc:
            if mode == "edge":
                raise
            print(f"neural voice unavailable ({type(exc).__name__}); using offline voice")
    if mode != "off" and shutil.which("espeak-ng"):
        clips = []
        for i, text in enumerate(lines):
            f = folder / f"line{i:02d}.wav"
            subprocess.run(["espeak-ng", "-v", lang, "-s", "165", "-p", "38", "-w", str(f), text], check=True)
            clips.append(decode(f))
        return clips, "espeak-ng"
    return [np.zeros(0, np.float32) for _ in lines], "none"
