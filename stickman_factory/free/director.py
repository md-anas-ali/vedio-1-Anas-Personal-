"""AI director writes a new scene JSON each run; similar videos are rejected."""
from __future__ import annotations

import argparse
import json
import random
import time
from pathlib import Path

from ..story.llm import _http, _models, endpoints
from .engine import POSES, render

HISTORY = Path("stickman_factory/state/free_history.json")

PROMPT = """You direct an original 9:16 stickman short (1080x1920, x right, y down, ground is wherever you draw it).
Invent a new place, metaphor, visual style and colour palette. Never imitate an existing video.
Topic: {topic}. All captions in English. Avoid these earlier titles: {titles}
Reply with JSON only:
{{"title":"","style":"neon|chalk|paper|flat","scenes":[{{"dur":6,"caption":"","mood":"sad|bright","intensity":0.3,"wind":0,"clouds":0,"bg":["#rrggbb","#rrggbb"],
"camera":[{{"t":0,"zoom":1,"x":540,"y":960}}],
"objects":[{{"type":"circle|rect|line|poly|tree|ground","color":"#rrggbb","x":0,"y":0,"radius":50,"w":100,"h":100,"width":0,"points":[[0,0],[100,0]],
"keys":[{{"t":0,"x":0,"y":0,"s":1,"r":0,"a":1}}]}}],
"actors":[{{"color":"#rrggbb","size":1.3,"face":1,"keys":[{{"t":0,"x":200,"y":1400,"pose":"walk"}}]}}],
"particles":{{"count":60,"color":"#rrggbb","vx":0,"vy":80,"size":5}},
"sfx":[{{"t":1,"kind":"hit|thunder|whoosh|chime|pop"}}]}}]}}
Poses: walk, {poses}. actor y is the feet. points are relative to the object's x,y; width>0 means outline only.
6 to 8 scenes of 4-8 s, 8 to 25 objects each, built into recognisable things, with movement in every scene, and the actor touching what it works on.
The first scene must hook in 2 seconds.
intensity 0..1 drives the music: calm start, rising tension, one peak above 0.8, then relief. wind 0..1 and clouds 0..1 animate weather.
Optional ready-made art, use only when the story needs it: tree (x, y at trunk base, s, height, roots 0..1, seed, color of leaves) and
ground (y, color, grass)."""


def words(story):
    text = json.dumps([[s.get("bg"), s.get("caption"), [o.get("color") for o in s.get("objects", [])]] for s in story["scenes"]])
    return sorted(set(text.lower().replace('"', " ").replace(",", " ").split()))


def check(story, history):
    if story.get("style") not in ("neon", "chalk", "paper", "flat"):
        raise ValueError("bad style")
    scenes = story.get("scenes", [])
    if not 3 <= len(scenes) <= 10 or not all(2 <= float(s.get("dur", 0)) <= 10 for s in scenes):
        raise ValueError("bad scene count or duration")
    if not all(0 <= float(s.get("intensity", .4)) <= 1 for s in scenes):
        raise ValueError("intensity must be 0..1")
    new = set(words(story))
    for old in history[-200:]:
        if len(new & set(old["words"])) / max(1, len(new | set(old["words"]))) > .4:
            raise ValueError(f"too similar to {old['title']}")


def ask(topic, history, out):
    prompt = PROMPT.format(topic=topic or "choose a fresh one", titles=[h["title"] for h in history[-30:]],
                           poses=", ".join(p for p in POSES if not p.startswith("walk_")))
    errors = []
    for name, base, key, prefs in endpoints():
        try:
            for model in _models(name, base, key, prefs):
                try:
                    reply = _http(f"{base}/chat/completions", key, {"model": model, "temperature": 1.0,
                                  "messages": [{"role": "user", "content": prompt}]})["choices"][0]["message"]["content"]
                    story = json.loads(reply[reply.find("{"): reply.rfind("}") + 1])
                    check(story, history)
                    story["seed"] = random.randrange(10 ** 8)
                    render(story, out)  # a broken scene raises here and the next model is tried
                    return story
                except Exception as exc:
                    errors.append(f"{name}/{model}: {str(exc)[:150]}")
        except Exception as exc:
            errors.append(f"{name}: {str(exc)[:150]}")
    raise SystemExit("No video made. " + ("; ".join(errors[-5:]) or "Set GEMINI_API_KEY or GROQ_API_KEY."))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--topic", default="")
    ap.add_argument("--scene", help="render a ready scene JSON instead of asking the AI")
    ap.add_argument("--out", default="outputs/free")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    video = out / f"free_{int(time.time())}.mp4"
    if a.scene:
        render(json.loads(Path(a.scene).read_text()), video)
    else:
        history = json.loads(HISTORY.read_text()) if HISTORY.exists() else []
        story = ask(a.topic.strip(), history, video)
        video.with_suffix(".json").write_text(json.dumps(story, indent=1))
        history.append({"title": str(story.get("title", "")), "words": words(story)})
        HISTORY.parent.mkdir(parents=True, exist_ok=True)
        HISTORY.write_text(json.dumps(history[-200:]))
    print(video)


if __name__ == "__main__":
    main()
