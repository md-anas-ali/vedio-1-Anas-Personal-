"""FreeLLMAPI gateway plus native Gemini (which can listen to the song). Keys may be comma separated."""
from __future__ import annotations

import base64
import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path

from .keycheck import key_ok

GEMINI = "https://generativelanguage.googleapis.com/v1beta"
MIME = {".mp3": "audio/mpeg", ".wav": "audio/wav", ".ogg": "audio/ogg", ".m4a": "audio/mp4"}


def keys(name: str) -> list[str]:
    return [k for k in re.split(r"[,;\s]+", os.getenv(name, "")) if k]


def _http(url: str, headers: dict, body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read().decode())


def parse_json(text: str) -> dict:
    return json.loads(text[text.find("{"): text.rfind("}") + 1])


def _gemini_models(key: str) -> list[str]:
    if os.getenv("GEMINI_MODEL"):
        return [os.environ["GEMINI_MODEL"]]
    found = _http(f"{GEMINI}/models?pageSize=200", {"x-goog-api-key": key}).get("models", [])
    names = [m["name"].removeprefix("models/") for m in found
             if "generateContent" in m.get("supportedGenerationMethods", [])]
    flash = [n for n in names if re.fullmatch(r"gemini-[\d.]+-flash", n)]
    flash.sort(key=lambda n: [int(x) for x in re.findall(r"\d+", n)], reverse=True)
    best = (flash or [n for n in names if "flash" in n])[:3]
    return best[1:] + best[:1]  # next best first, the busiest (newest) one last


def _gemini(prompt: str, check, audio: Path | None, errors: list[str], images: list[bytes] = ()):
    for key in keys("GEMINI_API_KEY"):
        if not key_ok("GEMINI_API_KEY", f"{GEMINI}/openai", key):
            errors.append("gemini: wrong key, not used")
            continue
        try:
            for model in _gemini_models(key):
                parts: list[dict] = [{"text": prompt}]
                if audio and audio.stat().st_size < 14_000_000:  # inline request limit
                    parts.append({"inline_data": {"mime_type": MIME[audio.suffix.lower()],
                                                  "data": base64.b64encode(audio.read_bytes()).decode()}})
                for image in images:
                    parts.append({"inline_data": {"mime_type": "image/jpeg",
                                                  "data": base64.b64encode(image).decode()}})
                try:
                    res = _http(f"{GEMINI}/models/{model}:generateContent", {"x-goog-api-key": key},
                                {"contents": [{"parts": parts}],
                                 "generationConfig": {"responseMimeType": "application/json", "temperature": 0.9}})
                    text = "".join(p.get("text", "") for p in res["candidates"][0]["content"]["parts"])
                    return check(parse_json(text))
                except Exception as exc:
                    errors.append(f"{model}: {str(exc)[:150]}")
        except Exception as exc:
            errors.append(f"gemini: {str(exc)[:150]}")


def _gateway(prompt: str, check, errors: list[str], images: list[bytes] = ()):
    """FreeLLMAPI (or any OpenAI-compatible endpoint): named models only, in order; a failure moves to the next."""
    base = os.getenv("LLM_BASE_URL", "").rstrip("/")
    models = [m for m in (os.getenv("LLM_MODELS") or os.getenv("LLM_MODEL") or "").split(",") if m and m != "auto"]
    if base and not models:
        errors.append("set LLM_MODEL for this endpoint (auto is not used)")
    content = prompt if not images else [{"type": "text", "text": prompt}] + [
        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(i).decode()}}
        for i in images]
    for model in models if base else []:
        for key in keys("LLM_API_KEY"):
            try:
                res = _http(f"{base}/chat/completions", {"Authorization": f"Bearer {key}"},
                            {"model": model, "messages": [{"role": "user", "content": content}]})
                result = check(parse_json(res["choices"][0]["message"]["content"]))
                print(f"planned by {model}", flush=True)
                return result
            except Exception as exc:  # busy (429/503), down, or unusable answer
                errors.append(f"{model}: {str(exc)[:150]}")
                print(f"{model} failed, trying the next: {str(exc)[:150]}", flush=True)


def ask(prompt: str, check, audio: Path | None = None, images: list[bytes] = ()):
    """FreeLLMAPI first; Gemini first when it has to listen or look. The other one is the fallback."""
    errors: list[str] = []
    steps = [lambda: _gateway(prompt, check, errors, images),
             lambda: _gemini(prompt, check, audio, errors, images)]
    for step in steps[::-1] if audio or images else steps:
        result = step()
        if result is not None:
            return result
    raise SystemExit("No plan. " + ("; ".join(errors[-5:]) or "add a provider key"))
