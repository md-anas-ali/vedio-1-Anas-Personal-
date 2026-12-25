"""Checkpoint store on a GitHub Release (uses the gh CLI). Best-effort: never fails a render.
Off unless CKPT_TAG is set."""
import os
import subprocess
from pathlib import Path


def _gh(*args) -> bool:
    try:
        return subprocess.run(["gh", "release", *args], capture_output=True, timeout=300).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def restore(folder: Path) -> None:
    tag = os.getenv("CKPT_TAG", "")
    folder.mkdir(parents=True, exist_ok=True)
    if tag and _gh("download", tag, "--dir", str(folder), "--clobber"):
        print(f"checkpoint restored: {sorted(p.name for p in folder.iterdir())}")


def save(path: Path) -> None:
    tag = os.getenv("CKPT_TAG", "")
    if not tag:
        return
    if not _gh("view", tag):
        _gh("create", tag, "--prerelease", "--title", tag, "--notes", "temporary render checkpoint")
    if not _gh("upload", tag, str(path), "--clobber"):
        print(f"checkpoint save skipped: {path.name}")
