from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import subprocess
import sys
import time
from pathlib import Path

from . import qa
from .audio import extras, sound, voice
from .render import nature
from .render.engine import render_video
from .render.worlds import WORLDS
from .story.llm import endpoints, llm_story
from .story.memory import History
from .story.writer import builtin_story, finish

MIN_BEAT = {"intro": 2.4, "work": 2.6, "fail": 2.2, "despair": 2.4, "insight": 2.4, "push": 2.6, "triumph": 3.2}


def a_tts_on(tts: str) -> bool:
    return tts != "off"


def make(topic: str, lang: str, seed: int, out_root: Path, history: History, use_llm: str, tts: str, music: str = "auto", use_extras: bool = True, quality: str = "standard") -> bool:
    story, note = None, ""
    if use_llm != "off" and any(True for _ in endpoints()):
        try:
            story = llm_story(topic, lang, seed, history)
        except Exception as exc:
            note = str(exc)
            if use_llm == "require":
                raise
            print(f"LLM writer failed, using built-in writer: {note}")
    elif use_llm == "require":
        raise RuntimeError("LLM required but no API key is set")
    story = finish(story or builtin_story(topic, lang, seed, history), history)
    story["llm_error"] = note
    choices = extras.STYLES + (["own"] if use_extras and extras.available()["own_music"] else [])
    if music == "auto":  # rotate so consecutive videos do not sound alike
        music = history.pick(random.Random(seed), "music", choices)
    story["music_style"], story["quality"] = music, quality
    vid = f"{story['world']}_{seed % 10**8:08d}"
    out = out_root / vid
    out.mkdir(parents=True, exist_ok=True)

    clips, story["voice"] = voice.speak([b["line"] for b in story["beats"]], lang, seed, out / "voice", tts)
    if os.getenv("GITHUB_ACTIONS") and a_tts_on(tts) and not story["voice"].startswith("edge"):
        print(f"::warning::Neural voice not used (voice={story['voice']}). Re-run to retry edge-tts.")
    if tts != "off" and os.getenv("GITHUB_ACTIONS") and not story["voice"].startswith("edge"):
        print(f"::warning::Neural voice not used (voice={story['voice']}). Re-run to retry edge-tts.")
    at = 0.0
    for b, clip in zip(story["beats"], clips):
        spoken = len(clip) / voice.SR
        b["voice_dur"] = round(spoken, 2)
        length = max(MIN_BEAT[b["role"]], spoken + 0.45)
        b["start"], b["end"] = round(at * 30) / 30, round((at + length) * 30) / 30
        at = b["end"]

    print(f"[{vid}] world={story['world']} arc={story['arc']} writer={story['source']} voice={story['voice']} length={at:.1f}s", flush=True)
    t0 = time.time()
    silent, wav, final = out / "silent.mp4", out / "audio.wav", out / "final.mp4"
    render_video(story, silent, quality=quality, use_extras=use_extras)
    actions = [WORLDS[story["world"]].actions[b["role"]] for b in story["beats"]]
    story["music_used"] = sound.mixdown(story["beats"], clips, actions, seed, wav, music, use_extras)
    print(f"[{vid}] music={story['music_used']}")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(silent), "-i", str(wav), "-c:v", "copy", "-c:a", "aac",
                    "-b:a", "192k", "-movflags", "+faststart", str(final)], check=True)
    silent.unlink()
    wav.unlink()
    report = qa.check(final, story)
    (out / "story.json").write_text(json.dumps(story, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "qa_report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(f"[{vid}] rendered in {time.time() - t0:.0f}s qa_passed={report['passed']} {[k for k, ok in report['checks'].items() if not ok]}")
    if report["passed"]:
        history.add(story)
    return report["passed"]


def main() -> None:
    ap = argparse.ArgumentParser(prog="stickman_factory")
    ap.add_argument("--topic", default=os.getenv("TOPIC", ""))
    ap.add_argument("--lang", default=os.getenv("VIDEO_LANG") or "bn", choices=["bn", "en"])
    ap.add_argument("--count", type=int, default=int(os.getenv("COUNT") or 1))
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--out", default="outputs")
    ap.add_argument("--history", default="stickman_factory/state/history.json")
    ap.add_argument("--llm", default=os.getenv("USE_LLM") or "auto", choices=["auto", "off", "require"])
    ap.add_argument("--tts", default=os.getenv("TTS") or "auto", choices=["auto", "edge", "espeak", "off"])
    ap.add_argument("--music", default=os.getenv("MUSIC_STYLE") or "auto", choices=["auto", "cinematic", "beat", "own"])
    ap.add_argument("--extras", default=os.getenv("USE_EXTRAS") or "on", choices=["on", "off"])
    ap.add_argument("--quality", default=os.getenv("QUALITY") or "standard", choices=["standard", "high"])
    ap.add_argument("--art", default=os.getenv("ART_STYLE") or "rich", choices=["rich", "flat"])
    a = ap.parse_args()
    nature.ENABLED = a.art == "rich"
    history = History(Path(a.history))
    ok = True
    for n in range(a.count):
        seed = a.seed + n if a.seed is not None else int.from_bytes(hashlib.sha256(os.urandom(16)).digest()[:4], "big")
        ok &= make(a.topic.strip(), a.lang, seed, Path(a.out), history, a.llm, a.tts, a.music, a.extras == "on", a.quality)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
