"""python -m pipeline write|voice|music|render|check   (all files live in out/)"""
import importlib
import os
import sys
from pathlib import Path

OUT = Path(os.getenv("OUT_DIR", "out"))
STEPS = ("write", "voice", "music", "render", "check")


def main() -> None:
    step = sys.argv[1] if len(sys.argv) > 1 else ""
    if step not in STEPS:
        raise SystemExit(__doc__)
    OUT.mkdir(parents=True, exist_ok=True)
    module = importlib.import_module(f"pipeline.{step}")
    if step == "write":
        module.make(os.getenv("TOPIC", "").strip(), OUT)
    else:
        module.make(OUT)


if __name__ == "__main__":
    main()
