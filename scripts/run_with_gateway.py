"""Start FreeLLMAPI on this machine, run the video pipeline against it, then stop it."""
import json
import os
import secrets
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

PROVIDERS = {
    "GROQ_API_KEY": "groq",
    "GEMINI_API_KEY": "google",
    "OPENROUTER_API_KEY": "openrouter",
    "CEREBRAS_API_KEY": "cerebras",
    "MISTRAL_API_KEY": "mistral",
}


def call(url: str, body: dict | None = None, token: str = "") -> dict:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode() if body is not None else None
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers), timeout=15) as resp:
        return json.loads(resp.read().decode())


def main() -> int:
    server_dir = Path(os.getenv("FREELLMAPI_DIR", "freellmapi")).resolve()
    config = json.loads(os.getenv("FREELLM_EXTRA_JSON", "").strip() or "{}")
    keys = [{"platform": platform, "key": os.environ[name].strip()}
            for name, platform in PROVIDERS.items() if os.getenv(name, "").strip()]
    if not keys and not config.get("customProviders"):
        print("No provider key found. Add at least one of: " + ", ".join(PROVIDERS))
        return 1

    email, password = "bot@example.com", secrets.token_urlsafe(24)
    config.update(admin={"email": email, "password": password}, keys=keys)
    server_env = {
        **os.environ,
        "NODE_ENV": "production",
        "HOST": "127.0.0.1",
        "PORT": "3001",
        "ENCRYPTION_KEY": secrets.token_hex(32),
        "FREEAPI_CONFIG_JSON": json.dumps(config),
        # Fresh database outside the cached build folder: each run has new passwords and keys.
        "FREEAPI_DB_PATH": str(Path(tempfile.mkdtemp()) / "freellmapi.db"),
    }
    base = "http://127.0.0.1:3001"
    log_path = Path("freellmapi.log").resolve()
    with log_path.open("w") as log:
        server = subprocess.Popen(["node", "server/dist/index.js"], cwd=server_dir, env=server_env,
                                  stdout=log, stderr=subprocess.STDOUT)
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

            run_env = {**os.environ, "LLM_BASE_URL": f"{base}/v1", "LLM_API_KEY": api_key}
            code = subprocess.call([sys.executable, "-m", "stickman_factory.cli", "run",
                                    "--root", os.getenv("FACTORY_ROOT", "stickman_factory")], env=run_env)
        except Exception as exc:
            print(f"Gateway error: {exc}")
            code = 1
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
    if code:
        print("--- FreeLLMAPI log (last 40 lines) ---")
        print("\n".join(log_path.read_text(errors="replace").splitlines()[-40:]))
    return code


if __name__ == "__main__":
    sys.exit(main())
