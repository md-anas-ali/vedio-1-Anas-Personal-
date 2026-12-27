#!/usr/bin/env python3
"""Wake one free/Pro Google Colab GPU (official Colab API + MCP) and attach it to THIS repo as an ephemeral runner.

Ported from MICROFLOW's wake_gpu_pool.py (Colab OAuth/MCP path only).
Env: GH_TOKEN (PAT with Administration read/write), GITHUB_REPOSITORY, GITHUB_RUN_ID, GITHUB_RUN_ATTEMPT,
     COLAB_CLIENT_ID, COLAB_CLIENT_SECRET, COLAB_REFRESH_TOKEN
Optional: COLAB_ACCELERATOR, COLAB_QUOTA_PROJECT, GPU_WAKE_POLL_SECONDS (600), GPU_RUNNER_IDLE_TIMEOUT (900)
Outputs: runs_on (JSON), runtime (runtimes/<id>)
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

API = "https://api.github.com"
COLAB = "https://colaboratory.googleapis.com"


def log(msg: str) -> None:
    print(f"[wake {time.strftime('%H:%M:%S')}] {msg}", flush=True)


def envs(name: str) -> str:
    return (os.environ.get(name) or "").strip()


def set_output(key: str, value: str) -> None:
    p = os.environ.get("GITHUB_OUTPUT")
    if p:
        with open(p, "a") as f:
            f.write(f"{key}={value}\n")
    log(f"output {key}={value}")


# ------------------------------------------------------------------- GitHub
def gh(method: str, path: str, pat: str, body: bytes | None = None) -> dict:
    req = urllib.request.Request(API + path, data=body, method=method, headers={
        "Authorization": f"Bearer {pat}", "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "parable-gpu-wake"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode() or "{}")


@dataclass
class Ctx:
    repo: str
    pat: str
    run_id: str
    run_label: str
    idle_timeout: int
    _tokens: tuple[str, str] | None = field(default=None, repr=False)

    def runners(self) -> list[dict]:
        return gh("GET", f"/repos/{self.repo}/actions/runners?per_page=100", self.pat).get("runners", [])

    def tokens(self) -> tuple[str, str]:
        if not self._tokens:
            reg = gh("POST", f"/repos/{self.repo}/actions/runners/registration-token", self.pat, b"")["token"]
            rem = gh("POST", f"/repos/{self.repo}/actions/runners/remove-token", self.pat, b"")["token"]
            for t in (reg, rem):
                print(f"::add-mask::{t}", flush=True)
            self._tokens = (reg, rem)
        return self._tokens

    def runner_env(self, platform: str) -> dict[str, str]:
        reg, rem = self.tokens()
        return {"RUNNER_TOKEN": reg, "RUNNER_REMOVE_TOKEN": rem, "RUNNER_REPO": self.repo,
                "RUNNER_EXTRA_LABELS": self.run_label, "RUNNER_IDLE_TIMEOUT": str(self.idle_timeout),
                "RUNNER_PLATFORM": platform}


def labels_of(r: dict) -> set[str]:
    return {l.get("name", "") for l in r.get("labels", [])}


def online_gpu(runners: list[dict]) -> list[dict]:
    return [r for r in runners if r.get("status") == "online" and "gpu" in labels_of(r)]


class WakeError(RuntimeError):
    pass


def runtime_id() -> str:
    """One id per run attempt, shared by wake, keepalive and cleanup."""
    return f"parable-gpu-{envs('GITHUB_RUN_ID') or '0'}-{envs('GITHUB_RUN_ATTEMPT') or '1'}"[:63].rstrip("-")


def access_token() -> str:
    ids = [envs(n) for n in ("COLAB_CLIENT_ID", "COLAB_CLIENT_SECRET", "COLAB_REFRESH_TOKEN")]
    if not all(ids):
        raise WakeError("set COLAB_CLIENT_ID, COLAB_CLIENT_SECRET and COLAB_REFRESH_TOKEN")
    return _colab_oauth_token(*ids)


def auth_headers(token: str) -> dict:
    project = envs("COLAB_QUOTA_PROJECT")
    return {"Authorization": f"Bearer {token}", **({"x-goog-user-project": project} if project else {})}


def mcp_error(res: dict) -> str:
    """Non-empty when the RPC, the tool or the executed Python failed."""
    if res.get("error"):
        return json.dumps(res["error"])[:400]
    result = res.get("result") or {}
    failed = result.get("isError") or (result.get("structuredContent") or {}).get("executionError")
    return json.dumps(result)[:400] if failed else ""


def delete_runtime() -> None:
    try:
        _colab_http_json("DELETE", f"{COLAB}/v1beta/runtimes/{runtime_id()}", auth_headers(access_token()))
        log(f"deleted runtimes/{runtime_id()}")
    except WakeError as exc:
        if "HTTP 404" not in str(exc):
            raise
        log("runtime already gone")


def _colab_oauth_token(client_id: str, client_secret: str, refresh_token: str) -> str:
    """Exchange a Google OAuth 2.0 refresh token for a short-lived access token."""
    body = urllib.parse.urlencode({
        "client_id": client_id,
        "client_secret": client_secret,
        "refresh_token": refresh_token,
        "grant_type": "refresh_token",
    }).encode()
    req = urllib.request.Request(
        "https://oauth2.googleapis.com/token",
        data=body,
        method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded", "User-Agent": "parable-gpu-wake"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.loads(r.read().decode() or "{}")
    tok = data.get("access_token")
    if not tok:
        raise WakeError(f"colab oauth: missing access_token ({data.get('error', 'unknown')})")
    return str(tok)


def _colab_http_json(method: str, url: str, headers: dict, body: dict | None = None, timeout: int = 60) -> tuple[object, dict]:
    """JSON HTTP helper that includes the response error body in WakeError for debugging."""
    data = json.dumps(body).encode() if body is not None else None
    h = {"User-Agent": "parable-gpu-wake", **headers, **({"Content-Type": "application/json"} if data else {})}
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8", "replace")
            resp_hdrs = {k.lower(): v for k, v in r.headers.items()}
    except urllib.error.HTTPError as e:
        err_body = ""
        try:
            err_body = e.read().decode("utf-8", "replace")[:500]
        except Exception:
            pass
        raise WakeError(f"{method} {url} -> HTTP {e.code}: {' '.join(err_body.split())}") from e
    for line in raw.splitlines():     # MCP may stream progress notifications before the actual reply
        if line.startswith("data:"):
            chunk = line[5:].strip()
            if chunk and chunk != "[DONE]":
                message = json.loads(chunk)
                if "result" in message or "error" in message:
                    return message, resp_hdrs
    if raw.lstrip().startswith(("event:", "data:", ":")):
        raise WakeError(f"{method} {url}: stream ended without a result")
    return (json.loads(raw) if raw.strip() else {}), resp_hdrs


def _colab_mcp_execute(access_token: str, runtime_name: str, code: str, timeout: int = 120, session: str = "") -> dict:
    """Run Python code on a Colab runtime via Google's official hosted MCP endpoint."""
    url = "https://colaboratory.googleapis.com/mcp"
    base_hdr = {
        **auth_headers(access_token),
        "Accept": "application/json, text/event-stream",
    }
    # Step 1: MCP initialize (grab Mcp-Session-Id if server issues one)
    _, init_hdrs = _colab_http_json("POST", url, base_hdr, {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "parable-gpu-wake", "version": "1.0.0"},
        },
    })
    sess_id = init_hdrs.get("mcp-session-id")
    call_hdr = {**base_hdr, **({"Mcp-Session-Id": sess_id} if sess_id else {})}
    # Step 2: execute_code using the exact official schema (target = "runtime", NOT "parent")
    res, _ = _colab_http_json("POST", url, call_hdr, {
        "jsonrpc": "2.0",
        "id": 2,
        "method": "tools/call",
        "params": {"name": "execute_code", "arguments": {**({"session": f"{runtime_name}/sessions/{session}"} if session else {"runtime": runtime_name}),
                                                       "code": code}},
    }, timeout=timeout)
    return res if isinstance(res, dict) else {}


def _colab_pick_spec(access_token: str, preferred_accel: str = "") -> dict:
    """Pick an eligible GPU runtimeSpec key without hardcoding GPU model names.

    Google's /v1beta/runtimespecs API returns {variant, accelerator, shape, eligible}
    with no VRAM/TFLOPS fields. So by default we keep every eligible accelerator
    (including any future GPU names), rank purely by memory shape capability
    (HIGHMEM before STANDARD); gpu_infra/bootstrap.sh checks real VRAM
    after boot. COLAB_ACCELERATOR remains an optional explicit user pin.
    """
    hdr = auth_headers(access_token)
    res, _ = _colab_http_json("GET", "https://colaboratory.googleapis.com/v1beta/runtimespecs", hdr)
    specs = res.get("runtimeSpecs") if isinstance(res, dict) else []
    gpu_specs = [
        s for s in (specs or [])
        if isinstance(s, dict)
        and s.get("eligible")
        and isinstance(s.get("key"), dict)
        and str(s["key"].get("accelerator") or "").upper() not in ("", "NONE")
    ]
    if not gpu_specs:
        raise WakeError("colab: no eligible GPU runtime specs available right now")
    want = (preferred_accel or "").strip().upper()
    if want:
        for s in gpu_specs:
            if str(s["key"].get("accelerator") or "").upper() == want:
                return s["key"]
    def _shape_score(spec: dict) -> int:
        shape = str(spec["key"].get("shape") or "").upper()
        if "HIGHMEM" in shape or "HIGH_MEM" in shape:
            return 2
        if "STANDARD" in shape:
            return 1
        return 0
    best = max(enumerate(gpu_specs), key=lambda pair: (_shape_score(pair[1]), -pair[0]))[1]
    return best["key"]


def wake_colab_api(ctx: Ctx) -> bool:
    """Provision a Colab GPU runtime via the official Google Colab API and launch connect_gpu_runner.py."""
    token = access_token()
    hdr = auth_headers(token)
    want_accel = envs("COLAB_ACCELERATOR")
    spec_key = _colab_pick_spec(token, want_accel)
    rid = runtime_id()
    log(f"colab api: creating runtime {rid} (accelerator={spec_key.get('accelerator')})")

    op, _ = _colab_http_json(
        "POST",
        f"https://colaboratory.googleapis.com/v1beta/runtimes?runtimeId={urllib.parse.quote(rid)}",
        hdr,
        {"runtimeSpec": spec_key},
    )
    log(f"colab api: create operation received (done={bool(isinstance(op, dict) and op.get('done'))})")
    runtime_name = f"runtimes/{rid}"
    if isinstance(op, dict) and op.get("name") and not op.get("done"):
        op_name = op["name"]
        deadline = time.time() + 180
        while time.time() < deadline:
            cur, _ = _colab_http_json("GET", f"https://colaboratory.googleapis.com/v1beta/{op_name}", hdr)
            if isinstance(cur, dict) and cur.get("done"):
                if cur.get("error"):
                    raise WakeError(f"colab api: create failed ({cur['error']})")
                resp = cur.get("response") or {}
                if isinstance(resp, dict) and resp.get("name"):
                    runtime_name = resp["name"]
                break
            time.sleep(5)
        else:
            raise WakeError("colab api: timed out waiting for runtime assignment")
    elif isinstance(op, dict) and op.get("error"):
        raise WakeError(f"colab api: create error ({op['error']})")

    # Build self-contained bootstrap script (no PAT leaked unless already present in runner_env)
    renv = ctx.runner_env("colab")
    runner_code = Path(__file__).with_name('connect_gpu_runner.py').read_text('utf-8')
    bootstrap = (
        "import os, subprocess, sys\n"
        f"env = os.environ.copy()\n"
        f"env.update({json.dumps(renv)})\n"
        f"open('/tmp/connect_gpu_runner.py', 'w').write({json.dumps(runner_code)})\n"
        "logf = open('/tmp/parable-runner.log', 'w')\n"
        "p = subprocess.Popen([sys.executable, '/tmp/connect_gpu_runner.py'], "
        "env=env, stdout=logf, stderr=subprocess.STDOUT, start_new_session=True)\n"
        "print('parable colab runner pid:', p.pid)\n"
    )
    log(f"colab api: runtime ready ({runtime_name}), executing runner bootstrap via MCP ...")
    res = _colab_mcp_execute(token, runtime_name, bootstrap)
    if mcp_error(res):
        raise WakeError(f"colab mcp execute failed: {mcp_error(res)}")
    log(f"colab api: runtime {runtime_name} launched runner bootstrap")
    return True


def poll(ctx: Ctx, labelled: bool, seconds: int) -> dict | None:
    """Wait for the woken runner. Labelled wakes match only OUR run label (never steal another run's runner)."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            for r in online_gpu(ctx.runners()):
                ls = labels_of(r)
                if labelled and ctx.run_label in ls:
                    return r
                if not labelled and not r.get("busy") and not any(l.startswith("pf-") for l in ls):
                    return r
        except Exception as e:
            log(f"poll error: {e}")
        time.sleep(5)
    return None


def main() -> int:
    repo, pat = envs("GITHUB_REPOSITORY"), envs("GH_TOKEN")
    if not (repo and pat):
        log("::error::GITHUB_REPOSITORY and GH_TOKEN (secret GPU_RUNNER_PAT) are required")
        return 1
    label = f"pf-{envs('GITHUB_RUN_ID') or '0'}-{envs('GITHUB_RUN_ATTEMPT') or '1'}"
    ctx = Ctx(repo, pat, envs("GITHUB_RUN_ID") or "0", label, int(envs("GPU_RUNNER_IDLE_TIMEOUT") or 900))
    try:
        wake_colab_api(ctx)
        found = poll(ctx, True, int(envs("GPU_WAKE_POLL_SECONDS") or 600))
        if not found:
            raise WakeError("the Colab runner did not register in time")
    except Exception as exc:
        log(f"::error::{' '.join(str(exc).split())[:1600]}")
        try:
            delete_runtime()
        except Exception as cleanup:
            log(f"::warning::cleanup failed: {cleanup}")
        return 1
    log(f"runner '{found.get('name')}' is online")
    set_output("runs_on", json.dumps(["self-hosted", "gpu", label]))
    set_output("runtime", f"runtimes/{runtime_id()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
