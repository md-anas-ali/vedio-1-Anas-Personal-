"""The only LLM work: script.json, then storyboard.json, written through OpenCode -> FreeLLMAPI."""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

SETTINGS = ["park", "room", "city", "mountain", "night", "road", "office"]
ACTIONS = ["stand", "walk", "run", "sit", "think", "cheer", "sad", "point", "lift", "sleep"]
EMOTIONS = ["neutral", "happy", "sad", "surprised", "determined"]
PROPS = ["none", "tree", "book", "clock", "rock", "plant", "trophy", "phone", "bulb", "ladder"]

SCRIPT = """Write the narration for a vertical short video of about 50 seconds, told with a stickman.
Topic or source text (may be in any language; always write in ENGLISH): {topic}
Reply with one JSON object only, no other text:
{{"title": "max 40 characters", "lines": ["sentence", "..."]}}
Rules: 7 to 9 lines; each line is one short spoken sentence; 105 to 125 words in total; the first line is a hook;
the last line is the takeaway; plain English; no emojis, no stage directions, no invented statistics."""

BOARD = """You are a storyboard artist for a 2D stickman video. For EACH narration line choose one shot.
Lines: {lines}
Reply with one JSON object only, no other text:
{{"scenes": [{{"setting": "", "action": "", "emotion": "", "prop": "", "keyword": ""}}]}}
Exactly {n} scenes, in order. setting: one of {settings}. action: one of {actions}.
emotion: one of {emotions}. prop: one of {props}. keyword: 1 or 2 words copied from that line.
Vary settings and actions so neighbouring shots differ."""


def parse(text: str) -> dict:
    return json.loads(text[text.index("{"): text.rindex("}") + 1])


def clean(text) -> str:
    return " ".join(str(text).split())


def check_script(d: dict) -> dict:
    lines = [clean(x) for x in d["lines"] if clean(x)]
    words = sum(len(x.split()) for x in lines)
    if not 6 <= len(lines) <= 10 or not 85 <= words <= 145:
        raise ValueError(f"need 6-10 lines and 85-145 words, got {len(lines)} lines, {words} words")
    if any(re.search(r"[^\x20-\x7e\u2018\u2019\u201c\u201d\u2013\u2014\u2026]", x) for x in lines):
        raise ValueError("lines must be plain English")
    return {"title": clean(d.get("title", ""))[:40], "lines": lines}


def check_board(d: dict, n: int) -> dict:
    scenes = d["scenes"]
    if len(scenes) != n:
        raise ValueError(f"need exactly {n} scenes")

    def pick(value, allowed, default):
        return value if value in allowed else default

    return {"scenes": [{"setting": pick(s.get("setting"), SETTINGS, "park"),
                        "action": pick(s.get("action"), ACTIONS, "stand"),
                        "emotion": pick(s.get("emotion"), EMOTIONS, "neutral"),
                        "prop": pick(s.get("prop"), PROPS, "none"),
                        "keyword": clean(s.get("keyword", ""))[:18]} for s in scenes]}


def opencode(prompt: str, model: str, base: str, key: str) -> str:
    """One OpenCode run in an empty folder with every tool denied: it can only answer."""
    config = {
        "$schema": "https://opencode.ai/config.json",
        "autoupdate": False, "share": "disabled", "permission": {"*": "deny"},
        "provider": {"freellm": {"npm": "@ai-sdk/openai-compatible", "name": "FreeLLMAPI",
                                 "options": {"baseURL": base, "apiKey": key}, "models": {model: {}}}},
    }
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp, "opencode.json").write_text(json.dumps(config))
        run = subprocess.run([os.getenv("OPENCODE_BIN", "opencode"), "run", "--dir", tmp, "--model", f"freellm/{model}", prompt],
                             cwd=tmp, env={**os.environ, "PWD": tmp}, capture_output=True, text=True, timeout=240,
                             stdin=subprocess.DEVNULL)
    if run.returncode:
        raise RuntimeError(run.stderr[-300:])
    return run.stdout


def ask(prompt: str, check):
    base, key = os.getenv("LLM_BASE_URL", ""), os.getenv("LLM_API_KEY", "")
    models = [m for m in os.getenv("LLM_MODELS", "").split(",") if m]
    if not (base and key and models):
        raise SystemExit("No LLM gateway. Run this step through: python pipeline/gateway.py")
    errors = []
    for model in models:
        try:
            result = check(parse(opencode(prompt, model, base, key)))
            print(f"written by {model}", flush=True)
            return result
        except Exception as exc:
            errors.append(f"{model}: {str(exc)[:200]}")
            print(f"{model} failed, trying the next: {str(exc)[:200]}", flush=True)
    raise SystemExit("No usable answer. " + " | ".join(errors[-3:]))


def save(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def make(topic: str, out: Path) -> None:
    if not topic:
        raise SystemExit("TOPIC is empty")
    script = ask(SCRIPT.format(topic=topic[:1500]), check_script)
    save(out / "script.json", script)
    lines = script["lines"]
    board = ask(BOARD.format(lines=json.dumps(lines), n=len(lines), settings=SETTINGS, actions=ACTIONS,
                             emotions=EMOTIONS, props=PROPS), lambda d: check_board(d, len(lines)))
    save(out / "storyboard.json", board)
