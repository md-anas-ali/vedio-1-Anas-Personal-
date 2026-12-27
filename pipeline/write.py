"""The only LLM work: scene.json. Either an AI behind OpenCode -> FreeLLMAPI writes it (make),
or you paste JSON written in any other chat (paste). Both go through the same checker.
"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path

from .scene import check, load

ROOT = Path(__file__).resolve().parents[1]
ROUNDS = 3  # first answer + two corrections per model


def guide() -> str:
    return (ROOT / "AI_GUIDE.md").read_text(encoding="utf-8")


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
                             cwd=tmp, env={**os.environ, "PWD": tmp}, capture_output=True, text=True, timeout=420,
                             stdin=subprocess.DEVNULL)
    if run.returncode:
        raise RuntimeError(run.stderr[-300:])
    return run.stdout


def review(answer: str):
    """(data, errors)"""
    try:
        data = load(answer)
    except ValueError as exc:
        return None, [str(exc)]
    return data, check(data)


def fix_request(answer: str, errors: list) -> str:
    listed = "\n".join(f"- {e}" for e in errors[:30])
    more = f"\n(and {len(errors) - 30} more of the same kind)" if len(errors) > 30 else ""
    return (f"Your JSON has these mistakes:\n{listed}{more}\n\nFix all of them, keep the rest, and reply with the "
            f"complete corrected JSON object only.\n\nYour JSON:\n{answer[:45000]}")


def save(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def make(topic: str, out: Path) -> None:
    if not topic:
        raise SystemExit("TOPIC is empty")
    base, key = os.getenv("LLM_BASE_URL", ""), os.getenv("LLM_API_KEY", "")
    models = [m for m in os.getenv("LLM_MODELS", "").split(",") if m]
    if not (base and key and models):
        raise SystemExit("No LLM gateway. Run this step through: python pipeline/gateway.py")
    task = f"{guide()}\n{topic[:1500]}\n(The topic may be in any language; the video is in English.)"
    failures = []
    for model in models:
        prompt = task
        for attempt in range(1, ROUNDS + 1):
            try:
                answer = opencode(prompt, model, base, key)
            except Exception as exc:
                failures.append(f"{model}: {str(exc)[:200]}")
                print(f"{model} failed: {str(exc)[:200]}", flush=True)
                break
            data, errors = review(answer)
            if not errors:
                save(out / "scene.json", data)
                print(f"written by {model} (attempt {attempt})", flush=True)
                return
            failures.append(f"{model}: {errors[0]}")
            print(f"{model} attempt {attempt}: {len(errors)} mistake(s), e.g. {errors[0][:200]}", flush=True)
            prompt = f"{task}\n\n---\n{fix_request(answer, errors)}"
    raise SystemExit("No usable answer. " + " | ".join(failures[-3:]))


def paste(source: str, out: Path) -> None:
    """source = the JSON itself, or the path of a .json file in this repository."""
    text = source.strip()
    if text.endswith(".json") and "{" not in text:
        path = (ROOT / text).resolve()
        if not path.is_relative_to(ROOT) or not path.is_file():
            raise SystemExit(f"No such file in the repository: {text}")
        text = path.read_text(encoding="utf-8-sig")
    data, errors = review(text)
    if errors:
        request = fix_request("(your last JSON)", errors).rsplit("\n\nYour JSON:", 1)[0]
        summary = os.getenv("GITHUB_STEP_SUMMARY")
        if summary:  # ready to copy back into the chat that wrote the JSON
            with open(summary, "a", encoding="utf-8") as f:
                f.write(f"## Copy this back to your AI chat\n\n```text\n{request}\n```\n")
        print(request)
        raise SystemExit(f"The JSON has {len(errors)} mistake(s)")
    save(out / "scene.json", data)
    print("pasted JSON is valid")
