"""Start FreeLLMAPI on this machine, run the planning step against it, then stop it.

If the gateway cannot be used, the step still runs with the direct Gemini key.
"""
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from parable_factory.keycheck import BASES, key_ok  # noqa: E402

PROVIDERS = {
    "GROQ_API_KEY": "groq",
    "GEMINI_API_KEY": "google",
    "OPENROUTER_API_KEY": "openrouter",
    "CEREBRAS_API_KEY": "cerebras",
    "MISTRAL_API_KEY": "mistral",
}


def provider_keys() -> list:
    """Each secret may hold many keys, separated by new lines, commas or semicolons.

    FreeLLMAPI replaces a key that has the same platform and label, so every key gets its own label.
    """
    keys = []
    for name, platform in PROVIDERS.items():
        found = [k.strip() for k in re.split(r"[,;\s]+", os.getenv(name, "")) if k.strip()]
        for number, key in enumerate(dict.fromkeys(found), 1):  # drops duplicates, keeps order
            if os.getenv("GITHUB_ACTIONS"):
                print(f"::add-mask::{key}", flush=True)
            if not key_ok(name, BASES[name], key):
                print(f"{platform}-{number}: wrong key, not used", flush=True)
                continue
            keys.append({"platform": platform, "key": key, "label": f"{platform}-{number}"})
        if found:
            usable = sum(k["platform"] == platform for k in keys)
            print(f"{platform}: {usable} of {len(set(found))} key(s) usable", flush=True)
    return keys


def call(url: str, body: dict | None = None, token: str = "") -> dict:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode() if body is not None else None
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers), timeout=15) as resp:
        return json.loads(resp.read().decode())


SMALL = re.compile(r"lite|(?<![a-z])mini(?!max)|nano|tiny|small|instant|guard|compound")


def next_best_first(rows: list, limit: int = 8) -> list:
    """Model ids to try in order: the 2nd strongest first, the crowded flagship only as the last resort.

    Models with no usable key, disabled ones and small ones are left out. Among equal rank, the one served
    by more keys (more headroom) goes first.
    """
    usable = [r for r in rows if r.get("enabled") and r.get("keyCount", 0) > 0 and r.get("canonicalId")
              and not SMALL.search(r["canonicalId"].lower())]
    usable.sort(key=lambda r: (r.get("penalty", 0), r.get("intelligenceRank", 999), -r.get("keyCount", 0)))
    ids = list(dict.fromkeys(r["canonicalId"] for r in usable))[:limit]
    return ids[1:] + ids[:1]


def load_keys_file(path: Path = Path("keys.env")) -> None:
    """NAME=value lines for running on your own computer. Never commit this file."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        name, sep, value = line.partition("=")
        if sep and value.strip() and not name.strip().startswith("#"):
            os.environ.setdefault(name.strip(), value.strip().strip("\"'"))


def main() -> int:
    load_keys_file()
    os.environ.setdefault("PYTHONUTF8", "1")  # Bangla text on Windows
    command = sys.argv[1:] or [sys.executable, "-m", "parable_factory", "plan"]
    server_dir = Path(os.getenv("FREELLMAPI_DIR", "freellmapi")).resolve()
    config = json.loads(os.getenv("FREELLM_EXTRA_JSON", "").strip() or "{}")
    keys = provider_keys()
    if not (keys or config.get("customProviders")) or not (server_dir / "server/dist/index.js").exists():
        print("::warning::FreeLLMAPI not used (no usable key or not built); using direct keys")
        return subprocess.call(command)

    email, password = "bot@example.com", secrets.token_urlsafe(24)
    config.update(admin={"email": email, "password": password}, keys=keys)
    server_env = {
        **os.environ,
        "NODE_ENV": "production",
        "HOST": "127.0.0.1",
        "PORT": "3001",
        "ENCRYPTION_KEY": secrets.token_hex(32),
        "FREEAPI_CONFIG_JSON": json.dumps(config),
        "FREEAPI_DB_PATH": str(Path(tempfile.mkdtemp()) / "freellmapi.db"),  # fresh each run
    }
    base = "http://127.0.0.1:3001"
    log_path = Path(tempfile.gettempdir()) / "freellmapi.log"
    run_env = dict(os.environ)
    with log_path.open("w") as log:
        server = subprocess.Popen(["node", "server/dist/index.js"], cwd=server_dir, env=server_env,
                                  stdout=log, stderr=subprocess.STDOUT)
        try:
            try:
                for _ in range(90):
                    if server.poll() is not None:
                        raise RuntimeError("FreeLLMAPI stopped during startup")
                    try:
                        call(f"{base}/api/ping")
                        break
                    except OSError:
                        time.sleep(1)
                else:
                    raise RuntimeError("FreeLLMAPI did not start within 90 seconds")
                token = call(f"{base}/api/auth/login", {"email": email, "password": password})["token"]
                api_key = call(f"{base}/api/settings/api-key", token=token)["apiKey"]
                if os.getenv("GITHUB_ACTIONS"):
                    print(f"::add-mask::{api_key}", flush=True)
                models = next_best_first(call(f"{base}/api/fallback", token=token))
                if os.getenv("LLM_MODEL"):
                    models.insert(0, os.environ["LLM_MODEL"])
                if not models:
                    raise RuntimeError("no usable model for these keys")
                run_env.update(LLM_BASE_URL=f"{base}/v1", LLM_API_KEY=api_key, LLM_MODELS=",".join(models))
                print("model order:", " -> ".join(models), flush=True)
                print("FreeLLMAPI gateway ready", flush=True)
            except Exception as exc:
                print(f"::warning::Gateway error, using direct keys: {exc}")
                print("\n".join(log_path.read_text(errors="replace").splitlines()[-40:]))
            return subprocess.call(command, env=run_env)
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()


if __name__ == "__main__":
    sys.exit(main())
