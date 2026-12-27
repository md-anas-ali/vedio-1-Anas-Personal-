"""python -m pipeline paste|write|voice|music|render|check   (all files live in out/)"""
import importlib
import os
import sys
from pathlib import Path

OUT = Path(os.getenv("OUT_DIR", "out"))
STEPS = ("paste", "write", "voice", "music", "render", "check")


def main() -> None:
    step = sys.argv[1] if len(sys.argv) > 1 else ""
    if step not in STEPS:
        raise SystemExit(__doc__)
    OUT.mkdir(parents=True, exist_ok=True)
    module = importlib.import_module("pipeline." + ("write" if step == "paste" else step))
    if step == "paste":
        module.paste(os.getenv("SCENE_JSON", ""), OUT)
    elif step == "write":
        module.make(os.getenv("TOPIC", "").strip(), OUT)
    else:
        module.make(OUT)


if __name__ == "__main__":
    main()
