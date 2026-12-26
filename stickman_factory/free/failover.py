"""FreeLLMAPI-style failover: every key, every text model, best first and smallest last."""
from __future__ import annotations

import os
import re
import threading
import time
import urllib.error

from ..keycheck import key_ok
from ..story.llm import SKIP, _http, endpoints

NOT_TEXT = SKIP + ("rerank", "transcri", "speech", "orpheus", "safeguard", "imagen", "veo", "lyria",
                   "robotics", "computer-use", "aqa", "music")
SMALL = re.compile(r"lite|(?<![a-z])mini(?!max)|nano|tiny|small|instant|(?<![\d.])[0-9](\.\d+)?b(?![a-z])")
CALL_SECONDS = 90   # longest wait for one model
AUTH_STRIKES = 3    # 401/403 in a row before a key is dropped


def rank(ids, prefs):
    def key(i):
        low = i.lower()
        size = [float(n) for n in re.findall(r"(\d+(?:\.\d+)?)b(?![a-z])", low)]
        version = [-int(n) for n in re.findall(r"\d+", low)[:2]]
        pref = next((n for n, p in enumerate(prefs) if p in low), len(prefs))
        return (bool(SMALL.search(low)), pref, "preview" in low, -max(size, default=0), version, low)
    return sorted(set(ids), key=key)


def models(name, base, key):
    ids = [m["id"].removeprefix("models/") for m in _http(f"{base}/models", key).get("data", [])]
    ids = [i for i in ids if not any(s in i.lower() for s in NOT_TEXT)]
    if name == "OPENROUTER_API_KEY":
        ids = [i for i in ids if i.endswith(":free")]  # never spend money
    return ids


def queues(log):
    """One ranked model queue per key."""
    out, count = [], {}
    forced = os.getenv("LLM_MODEL", "").strip()
    for name, base, key, prefs in endpoints():
        count[name] = count.get(name, 0) + 1
        label = f"{name}#{count[name]}"
        if not key_ok(name, base, key):
            log(f"{label}: wrong key, not used")
            continue
        try:
            ranked = rank(models(name, base, key), prefs)
        except Exception as exc:
            log(f"{label}: model list failed: {str(exc)[:120]}")
            ranked = []
        first = ["auto"] if name == "custom" else []
        if forced:
            first.insert(0, forced)
        ranked = list(dict.fromkeys(first + ranked))
        if ranked:
            log(f"{label}: {len(ranked)} models")
            out.append(dict(label=label, base=base, key=key, models=ranked, strikes=0))
    return out


def chat(base, key, model, prompt):
    """One completion with a hard time limit, so a stalled model cannot eat the whole job."""
    box = {}

    def work():
        try:
            body = {"model": model, "temperature": 1.0, "messages": [{"role": "user", "content": prompt}]}
            box["ok"] = _http(f"{base}/chat/completions", key, body)["choices"][0]["message"]["content"]
        except Exception as exc:
            box["error"] = exc

    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    thread.join(CALL_SECONDS)
    if "ok" in box:
        return box["ok"]
    raise box.get("error") or TimeoutError(f"no answer in {CALL_SECONDS}s")


def first_success(prompt, use, budget_minutes=None, log=lambda m: print(m, flush=True)):
    """Try the best model of each key, then the next best of each, until use(reply) works."""
    budget = float(budget_minutes or os.getenv("LLM_BUDGET_MIN") or 30) * 60
    start, tried = time.monotonic(), 0
    live = queues(log)
    total = sum(len(q["models"]) for q in live)
    while any(q["models"] for q in live):
        for q in live:
            if not q["models"]:
                continue
            if time.monotonic() - start > budget:
                raise SystemExit(f"No video made. Time limit reached after {tried} of {total} models.")
            model = q["models"].pop(0)
            tried += 1
            try:
                result = use(chat(q["base"], q["key"], model, prompt))
                log(f"[{tried}/{total}] {q['label']}/{model}: OK")
                return result
            except Exception as exc:
                log(f"[{tried}/{total}] {q['label']}/{model}: {str(exc)[:150]}")
                denied = isinstance(exc, urllib.error.HTTPError) and exc.code in (401, 403)
                q["strikes"] = q["strikes"] + 1 if denied else 0
                if q["strikes"] >= AUTH_STRIKES:
                    log(f"{q['label']}: key refused {AUTH_STRIKES} times, skipping it")
                    q["models"] = []
    if not total:
        raise SystemExit("No video made. No usable API key or model.")
    raise SystemExit(f"No video made. All keys finished, {tried} of {total} models tried.")
