"""Story, scenes and timing. With a song the scenes fill the song; otherwise narration (edge-tts) sets the timing."""
from __future__ import annotations

import asyncio
import json
import os
import random
import shutil
import subprocess
import time
from pathlib import Path

from . import llm

FPS = 30
HISTORY = Path("state/history.json")
# Same-language voices, tried in this order when the service refuses one.
VOICES = {"bn": ["bn-BD-NabanitaNeural", "bn-BD-PradeepNeural", "bn-IN-TanishaaNeural"],
          "en": ["en-US-AndrewNeural", "en-US-BrianNeural", "en-US-AvaNeural"]}
WAITS = (5, 15, 30, 60)  # seconds between attempts: the free TTS service drops connections for a while
MUSIC_DIR = Path("assets/music")

PROMPT = """You plan a vertical 9:16 parable short drawn as a 2D cut-out illustration: soft gradient sky, dark outlines,
a white faceless jointed stickman, detailed environmental storytelling (soil layers, roots, rocks, weather, time passing).
Topic: {topic}
Do not reuse these titles: {titles}
{audio_rule}
Reply with JSON only:
{{"title":"","character":"one-sentence fixed look of the stickman",
"scenes":[{{"narration":"","seconds":6,"label":"YEAR 1","tags":[{{"text":"SHELTERED","x":0.17,"y":0.40}}],
"shots":["full English description of the picture","what changes a moment later"]}}]}}
Rules: {count} scenes; the first hooks immediately; clear cause and effect; the last delivers the moral.
"shots" has 3 to 4 items (key frames in time order), always English, concrete: composition, positions, pose, objects, light, weather. Never ask for
any text, letters, captions or split screen inside the picture. Keep the top fifth of the picture calm sky.
"narration", "label" and "tags" are in {language}; label is at most 20 characters; 0 to 3 tags; x and y are 0..1."""


def validate(data: dict, song: bool) -> dict:
    scenes = data.get("scenes")
    if not isinstance(scenes, list) or not 3 <= len(scenes) <= 12:
        raise ValueError("need 3-12 scenes")
    out = []
    for s in scenes:
        shots = [str(x).strip() for x in s.get("shots", []) if str(x).strip()][:4]
        narration = " ".join(str(s.get("narration", "")).split())
        if not shots or (not song and not narration):
            raise ValueError("every scene needs shots and narration")
        tags = [{"text": str(t["text"])[:20], "x": min(.9, max(.1, float(t["x"]))), "y": min(.85, max(.2, float(t["y"])))}
                for t in s.get("tags", [])[:3]]
        out.append({"narration": narration, "seconds": min(60.0, max(2.0, float(s.get("seconds", 5)))),
                    "label": str(s.get("label", ""))[:24], "tags": tags, "shots": shots})
    return {"title": str(data.get("title", ""))[:80], "character": str(data.get("character", ""))[:300], "scenes": out}


def duration(path: Path) -> float:
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                 str(path)], check=True, capture_output=True, text=True).stdout)


def fit(scenes: list[dict], total: float) -> None:
    """Scale scene lengths to the song, on frame boundaries, without drift."""
    scale, at, done = total / sum(s["seconds"] for s in scenes), 0.0, 0
    for s in scenes:
        at += s["seconds"] * scale
        end = round(at * FPS)
        s["seconds"], done = (end - done) / FPS, end


def speak(text: str, voice: str, out: Path) -> None:
    import edge_tts

    async def run():
        await edge_tts.Communicate(text, voice).save(str(out))

    for wait in (*WAITS, None):
        try:
            asyncio.run(run())
            return
        except Exception as exc:
            if wait is None:
                raise
            print(f"voice {voice} failed, retrying in {wait}s: {str(exc)[:150]}", flush=True)
            time.sleep(wait)


def narrate(scenes: list[dict], voices: list[str], out: Path) -> None:
    """One voice for the whole video: if a voice keeps failing, start again with the next one."""
    for n, voice in enumerate(voices):
        try:
            for i, s in enumerate(scenes):
                s["voice"] = f"voice_{i:02d}.mp3"
                speak(s["narration"], voice, out / s["voice"])
            return
        except Exception:
            if n == len(voices) - 1:
                raise
            print(f"voice {voice} unavailable, switching to {voices[n + 1]}", flush=True)


def pick_song(mode: str) -> Path | None:
    songs = sorted(p for p in MUSIC_DIR.glob("*") if p.suffix.lower() in llm.MIME)
    if mode == "song" and not songs:
        raise SystemExit(f"audio=song but {MUSIC_DIR} has no music file")
    return random.choice(songs) if songs and mode in ("auto", "song") else None


def make(topic: str, lang: str, mode: str, out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    history = json.loads(HISTORY.read_text(encoding="utf-8")) if HISTORY.exists() else []
    song = pick_song(mode)
    length = min(duration(song), float(os.getenv("MAX_SECONDS") or 90)) if song else 0
    rule = (f"A song of {length:.0f} seconds plays (attached when possible). Follow its mood and sections; "
            "scene seconds must add up to its length; narration may be empty." if song else
            "Each narration is one spoken sentence; the whole video is 40 to 60 seconds.")
    prompt = PROMPT.format(topic=topic or "choose a fresh, original one", titles=history[-30:], audio_rule=rule,
                           count="5 to 10", language="Bangla" if lang == "bn" else "English")
    plan = llm.ask(prompt, lambda d: validate(d, bool(song)), song)
    scenes = plan["scenes"]
    if song:
        shutil.copy(song, out / f"song{song.suffix.lower()}")
        plan["song"], plan["song_seconds"] = f"song{song.suffix.lower()}", length
        fit(scenes, length)
    else:
        forced = os.getenv("TTS_VOICE")
        narrate(scenes, [forced] if forced else VOICES[lang], out)
        for s in scenes:
            s["seconds"] = round((duration(out / s["voice"]) + 0.6) * FPS) / FPS
    (out / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    HISTORY.parent.mkdir(parents=True, exist_ok=True)
    HISTORY.write_text(json.dumps((history + [plan["title"]])[-200:], ensure_ascii=False), encoding="utf-8")
    return plan
