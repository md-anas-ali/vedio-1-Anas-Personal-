"""Health check for provider keys: a wrong key is never used."""
from __future__ import annotations

import functools
import urllib.error
import urllib.request

BASES = {
    "GEMINI_API_KEY": "https://generativelanguage.googleapis.com/v1beta/openai",
    "GROQ_API_KEY": "https://api.groq.com/openai/v1",
    "CEREBRAS_API_KEY": "https://api.cerebras.ai/v1",
    "MISTRAL_API_KEY": "https://api.mistral.ai/v1",
    "OPENROUTER_API_KEY": "https://openrouter.ai/api/v1",
}


@functools.lru_cache(maxsize=None)
def key_ok(name: str, base: str, key: str) -> bool:
    """False only when the provider says the key is wrong.

    Rate limits, server errors and network problems do not prove that, so the key is kept.
    """
    # OpenRouter's model list is public, so it needs the endpoint that reads the key itself.
    path = "key" if name == "OPENROUTER_API_KEY" else "models"
    try:
        req = urllib.request.Request(f"{base}/{path}", headers={"Authorization": f"Bearer {key}",
                                                               "User-Agent": "stickman-factory/3"})
        with urllib.request.urlopen(req, timeout=20):
            return True
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            return False
        if exc.code == 400:  # Gemini answers 400 for a wrong key
            text = exc.read().decode(errors="replace").lower()
            return not ("api key" in text or "api_key" in text)
        return True
    except Exception:
        return True
