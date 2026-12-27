"""Kokoro-82M speaks every line, faster-whisper times every word. Writes voice.wav and timing.json."""
from __future__ import annotations

import difflib
import json
import os
import re
from pathlib import Path

import numpy as np
import soundfile as sf

from .scene import load

RATE, FPS, PAD = 24000, 30, 0.3
# Model revisions are pinned so a run never picks up changed files.
KOKORO_REPO, KOKORO_REV = "hexgrad/Kokoro-82M", "f3ff3571791e39611d31c381e3a41a3af07b4987"
WHISPER_REPO, WHISPER_REV = "Systran/faster-whisper-base.en", "3d3d5dee26484f91867d81cb899cfcf72b96be6c"
VOICE = os.getenv("VOICE") or "af_heart"


def kokoro():
    from huggingface_hub import hf_hub_download
    from kokoro import KModel, KPipeline

    def get(name):
        return hf_hub_download(KOKORO_REPO, name, revision=KOKORO_REV)

    model = KModel(repo_id=KOKORO_REPO, config=get("config.json"), model=get("kokoro-v1_0.pth")).eval()
    pipe = KPipeline(lang_code="a", repo_id=KOKORO_REPO, model=model)
    voice = get(f"voices/{VOICE}.pt")
    return lambda text, speed: np.concatenate([np.asarray(r.audio) for r in pipe(text, voice=voice, speed=speed)])


def fake(text: str, speed: float) -> np.ndarray:
    """Test stand-in (FAKE_VOICE=1): one soft beep per word, no models needed."""
    n = int(RATE * 0.38 / speed)
    beep = 0.2 * np.sin(2 * np.pi * 220 * np.arange(n) / RATE) * np.hanning(n)
    return np.concatenate([beep for _ in text.split()]).astype(np.float32)


def whisper():
    from faster_whisper import WhisperModel
    from huggingface_hub import snapshot_download

    model = WhisperModel(snapshot_download(WHISPER_REPO, revision=WHISPER_REV), device="cpu", compute_type="int8")

    def words(path: Path):
        segments, _ = model.transcribe(str(path), language="en", word_timestamps=True)
        return [(w.word, w.start, w.end) for s in segments for w in s.words]

    return words


def norm(word: str) -> str:
    return re.sub(r"[^a-z0-9]", "", word.lower())


def align(text: str, heard: list, seconds: float) -> list:
    """Captions show the script's words; times come from what was heard, gaps are filled evenly."""
    words = text.split()
    times = [None] * len(words)
    match = difflib.SequenceMatcher(a=[norm(w) for w in words], b=[norm(h[0]) for h in heard], autojunk=False)
    for a, b, size in match.get_matching_blocks():
        for k in range(size):
            times[a + k] = (heard[b + k][1], heard[b + k][2])
    i = 0
    while i < len(words):
        if times[i] is None:
            j = i
            while j < len(words) and times[j] is None:
                j += 1
            lo = times[i - 1][1] if i else 0.0
            hi = times[j][0] if j < len(words) else seconds
            step = max(0.0, hi - lo) / (j - i)
            for k in range(i, j):
                times[k] = (lo + step * (k - i), lo + step * (k - i + 1))
            i = j
        i += 1
    return [{"w": w, "s": round(min(s, seconds), 3), "e": round(min(max(e, s), seconds), 3)}
            for w, (s, e) in zip(words, times)]


def make(out: Path) -> None:
    lines = [s["line"] for s in load((out / "scene.json").read_text(encoding="utf-8"))["scenes"]]
    is_fake = os.getenv("FAKE_VOICE") == "1"
    speak = fake if is_fake else kokoro()
    speed = 1.0
    for _ in range(3):  # aim for about 50 seconds by changing the speaking speed
        audio = [speak(t, speed) for t in lines]
        total = sum(len(a) / RATE + PAD for a in audio)
        print(f"speed {speed:.2f}: {total:.1f}s", flush=True)
        if 46 <= total <= 55 or (speed >= 1.2 and total > 55) or (speed <= 0.85 and total < 46):
            break
        speed = min(1.2, max(0.85, speed * total / 50))
    if not 35 <= total <= 70:
        raise SystemExit(f"narration is {total:.0f}s, too far from 50s; run again")
    listen = None if is_fake else whisper()
    scenes, track, at = [], [], 0
    for i, (text, a) in enumerate(zip(lines, audio)):
        frames = round((len(a) / RATE + PAD) * FPS)
        samples = frames * RATE // FPS
        block = np.zeros(samples, dtype=np.float32)
        block[:min(len(a), samples)] = a[:samples]
        path = out / f"line{i:02d}.wav"
        sf.write(path, a, RATE)
        words = align(text, listen(path) if listen else [], len(a) / RATE)
        scenes.append({"start": at / FPS, "duration": frames / FPS, "words": words})
        track.append(block)
        at += frames
    sf.write(out / "voice.wav", np.concatenate(track), RATE)
    (out / "timing.json").write_text(json.dumps({"duration": at / FPS, "scenes": scenes}, indent=1))
