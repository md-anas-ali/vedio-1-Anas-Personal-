"""LLM story writer over any OpenAI-compatible endpoint, with key and provider failover."""
from __future__ import annotations

import json
import os
import re
import urllib.request

from ..keycheck import key_ok
from ..render.worlds import WORLDS

PROVIDERS = [  # env var, base url, preferred model-name fragments
    ("GEMINI_API_KEY", "https://generativelanguage.googleapis.com/v1beta/openai", ["flash"]),
    ("GROQ_API_KEY", "https://api.groq.com/openai/v1", ["70b", "120b", "llama"]),
    ("CEREBRAS_API_KEY", "https://api.cerebras.ai/v1", ["120b", "70b", "llama"]),
    ("MISTRAL_API_KEY", "https://api.mistral.ai/v1", ["large", "medium", "small"]),
    ("OPENROUTER_API_KEY", "https://openrouter.ai/api/v1", [":free"]),
]
SKIP = ("embed", "whisper", "tts", "guard", "image", "audio", "moderation", "vision", "live", "ocr")

WORLD_HELP = {"climb": "climbing a cliff to a summit flag", "boulder": "pushing a boulder uphill",
              "wall": "hammering through a tall wall", "bridge": "building a plank bridge over a chasm",
              "lantern": "walking a dark forest path lighting lamps", "dig": "digging a tunnel towards crystals",
              "sea": "rowing a small boat through waves to a lighthouse"}


def endpoints():
    base, key = os.getenv("LLM_BASE_URL", "").strip(), os.getenv("LLM_API_KEY", "").strip()
    if base and key:
        yield "custom", base.rstrip("/"), key, []
    for env, url, prefs in PROVIDERS:
        for k in re.split(r"[,;\s]+", os.getenv(env, "")):
            if k:
                yield env, url, k, prefs


def _http(url, key, body=None):
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body else None,
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                                          "User-Agent": "stickman-factory/3"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode())


def _models(name, base, key, prefs):
    if os.getenv("LLM_MODEL", "").strip():
        return [os.getenv("LLM_MODEL").strip()]
    if name == "custom":
        return ["auto"]
    ids = [m["id"].removeprefix("models/") for m in _http(f"{base}/models", key).get("data", [])]
    ids = [i for i in ids if not any(s in i.lower() for s in SKIP)]
    ranked = []
    for p in prefs:
        ranked += sorted((i for i in ids if p in i.lower()), key=lambda i: ("preview" in i or "lite" in i, [-int(n) for n in re.findall(r"\d+", i)[:2]]))
    return list(dict.fromkeys(ranked))[:3]


def validate(data: dict) -> list:
    if data.get("world") not in WORLDS:
        raise ValueError("unknown world")
    beats = data.get("beats")
    if not isinstance(beats, list) or not 5 <= len(beats) <= 8:
        raise ValueError("need 5-8 beats")
    out, p = [], None
    for b in beats:
        role = b.get("role")
        if role not in WORLDS[data["world"]].actions:
            raise ValueError(f"unknown role {role}")
        line = " ".join(str(b.get("line", "")).split())
        if not 4 <= len(line) <= 90:
            raise ValueError("line must be 4-90 characters")
        p1 = max(0.0, min(1.0, float(b.get("progress", 0))))
        p0 = (-0.14 if role == "intro" else p1) if p is None else p
        if p is not None:  # the picture must agree with the role
            if role in ("despair", "insight"):
                p1 = p0
            elif role == "fail":
                p1 = min(p1, max(0.0, p0 - 0.15))
            elif role in ("work", "push"):
                p1 = max(p1, min(1.0, p0 + 0.15))
        if role == "intro":
            p0, p1 = -0.14, 0.0
        shot = b.get("shot") if b.get("shot") in ("wide", "medium", "close") else "medium"
        out.append(dict(role=role, p0=p0, p1=p1, shot=shot, line=line, label=str(b.get("label", ""))[:20]))
        p = p1
    if out[-1]["role"] != "triumph":
        raise ValueError("last beat must be triumph")
    out[-1]["p1"] = 1.0
    return out


def llm_story(topic: str, lang: str, seed: int, history) -> dict:
    """Raises if no key works."""
    recent = [r.get("title", "") for r in history.runs[-15:]]
    worlds = [w for w in WORLDS if history.age("world", w) >= 3]
    prompt = (
        "You write short vertical motivational videos acted by a silent stickman with a voiceover.\n"
        f"Topic: {topic or 'choose a fresh one yourself'}\nLanguage of title, line and label: {'Bangla' if lang == 'bn' else 'English'}\n"
        f"Choose one world from: {json.dumps({w: WORLD_HELP[w] for w in worlds or WORLDS})}\n"
        "Write 6 to 8 beats. role is one of intro, work, fail, despair, insight, push, triumph. The order is free "
        "(you may open on a failure), but the last beat is triumph. progress (0 to 1) is how far the task is at the END of the beat; "
        "failure lowers it. shot is wide, medium or close. line is one spoken sentence under 70 characters, concrete and original, "
        "and it must match what the stickman is doing. "
        "Common sense: each line follows from the one before (cause, then effect), as one story about one person. "
        "Use one form of address throughout. Mention only things visible in the chosen world. "
        "Before triumph there must be effort, and after despair show why he gets up. label is a short optional time stamp like 'Day 30'.\n"
        f"Do not reuse these earlier titles: {json.dumps(recent, ensure_ascii=False)}\n"
        'Reply with JSON only: {"title":"","world":"","beats":[{"role":"","progress":0,"shot":"","line":"","label":""}]}')
    errors = []
    for name, base, key, prefs in endpoints():
        if not key_ok(name, base, key):
            errors.append(f"{name}: wrong key, not used")
            continue
        try:
            for model in _models(name, base, key, prefs):
                try:
                    reply = _http(f"{base}/chat/completions", key, {"model": model, "temperature": 0.95,
                                  "messages": [{"role": "user", "content": prompt}]})["choices"][0]["message"]["content"]
                    data = json.loads(reply[reply.find("{"): reply.rfind("}") + 1])
                    beats = validate(data)
                    if history.similarity([b["line"] for b in beats]) >= 0.45:
                        raise ValueError("too similar to an earlier video")
                    return dict(title=str(data.get("title") or topic)[:48], topic=topic, world=data["world"], arc="llm",
                                lang=lang, seed=seed, beats=beats, source=f"llm:{name}:{model}")
                except Exception as exc:  # try the next model
                    errors.append(f"{name}/{model}: {type(exc).__name__}: {str(exc)[:100]}")
        except Exception as exc:  # try the next key
            errors.append(f"{name}: {type(exc).__name__}: {str(exc)[:100]}")
    raise RuntimeError("; ".join(errors[-6:]) or "no API key configured")
