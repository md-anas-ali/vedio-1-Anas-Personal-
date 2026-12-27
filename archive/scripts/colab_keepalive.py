#!/usr/bin/env python3
"""Keep this run's Colab runtime busy while job "3." uses it, then DELETE it.

    colab_keepalive.py            watch and keep alive, delete when the GPU job ends
    colab_keepalive.py --delete   delete now (always() cleanup job)
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.request

import wake_gpu_pool as pool

CELL_SECONDS = 240
GPU_JOB_PREFIX = "3."
MAX_SECONDS = 5 * 3600


def gpu_job_done() -> bool:
    repo, run_id = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_RUN_ID"]
    req = urllib.request.Request(
        f"{pool.API}/repos/{repo}/actions/runs/{run_id}/jobs?filter=latest&per_page=50",
        headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}", "User-Agent": "parable-keepalive"})
    with urllib.request.urlopen(req, timeout=30) as r:
        jobs = json.load(r).get("jobs", [])
    return any(j["name"].startswith(GPU_JOB_PREFIX) and j["status"] == "completed" for j in jobs)


def main() -> int:
    if "--delete" in sys.argv:
        pool.delete_runtime()
        return 0
    name = f"runtimes/{pool.runtime_id()}"
    end, failures = time.monotonic() + MAX_SECONDS, 0
    while time.monotonic() < end and failures < 5:
        try:
            if gpu_job_done():
                break
            started = time.monotonic()
            res = pool._colab_mcp_execute(pool.access_token(), name, f"import time; time.sleep({CELL_SECONDS})",
                                          timeout=CELL_SECONDS + 90, session="keepalive")
            if pool.mcp_error(res):
                raise RuntimeError(pool.mcp_error(res))
            failures = 0
            pool.log(f"keepalive: busy for {time.monotonic() - started:.0f}s")
            if time.monotonic() - started < 30:
                time.sleep(60)
        except Exception as exc:
            failures += 1
            pool.log(f"::warning::keepalive failed ({failures}/5): {exc}")
            time.sleep(30)
    if failures >= 5:
        pool.log("::error::could not keep the runtime busy; the cleanup job will delete it")
        return 1
    pool.delete_runtime()
    return 0


if __name__ == "__main__":
    sys.exit(main())
