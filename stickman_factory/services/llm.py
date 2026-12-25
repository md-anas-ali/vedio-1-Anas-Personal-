"""One call to an OpenAI-compatible gateway (FreeLLMAPI, optionally behind Bifrost).

Model fallback happens inside the gateway, so this client calls it only once.
"""
import json
import os
import urllib.request


def model_name() -> str:
    """LLM_MODEL wins; otherwise the booster (fusion) unless BOOSTER=off."""
    chosen = os.getenv("LLM_MODEL", "").strip()
    if chosen:
        return chosen
    return "auto:smart" if os.getenv("BOOSTER", "").strip().lower() == "off" else "fusion"


def chat_json(prompt: str) -> dict:
    base = os.getenv("LLM_BASE_URL", "").strip().rstrip("/")
    key = os.getenv("LLM_API_KEY", "").strip()
    if not base or not key:
        raise RuntimeError("LLM_BASE_URL and LLM_API_KEY are required (GitHub repository Secrets).")
    payload = {
        "model": model_name(),
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.9,
    }
    req = urllib.request.Request(
        f"{base}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=400) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    text = data["choices"][0]["message"]["content"]
    # Free models often wrap JSON in prose or code fences.
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("Model reply contains no JSON object")
    return json.loads(text[start : end + 1])
