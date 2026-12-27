"""Background music: ACE-Step 1.5 (run before this, see acestep_gen.py); if it left nothing, a tune made by code."""
from __future__ import annotations

import json
import wave
from pathlib import Path

import numpy as np

RATE = 44100


def synth(path: Path, seconds: float) -> None:
    """Soft chords and plucks computed here: no third-party music and no third-party licence."""
    t = np.arange(int(RATE * seconds)) / RATE
    out = np.zeros_like(t)
    chords = [(57, 60, 64), (53, 57, 60), (48, 52, 55), (55, 59, 62)]
    bar = 4.0
    for k in range(int(seconds // bar) + 1):
        a, b = int(k * bar * RATE), min(len(t), int((k + 1) * bar * RATE))
        if b <= a:
            break
        local = t[a:b] - k * bar
        notes = chords[k % len(chords)]
        env = np.minimum(1, local / 0.8) * np.minimum(1, (bar - local) / 0.8)
        for n in notes:
            out[a:b] += 0.09 * env * np.sin(2 * np.pi * 440 * 2 ** ((n - 69) / 12) * local)
        for step in range(8):
            f = 440 * 2 ** ((notes[step % 3] + 12 - 69) / 12)
            since = local - step * 0.5
            on = since >= 0
            out[a:b][on] += 0.07 * np.exp(-5 * since[on]) * np.sin(2 * np.pi * f * since[on])
    pcm = (np.clip(out, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm.tobytes())


def make(out: Path) -> None:
    if (out / "music.wav").exists():
        source = "ACE-Step 1.5"
    else:
        synth(out / "music.wav", json.loads((out / "timing.json").read_text())["duration"])
        source = "built-in synth (ACE-Step did not produce a file)"
        print(f"::warning::Music: {source}")
    (out / "music_source.txt").write_text(source + "\n")
