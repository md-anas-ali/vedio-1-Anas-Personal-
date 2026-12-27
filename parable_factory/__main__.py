import argparse
import os
from pathlib import Path


def main() -> None:
    ap = argparse.ArgumentParser(prog="parable_factory")
    ap.add_argument("step", choices=["plan", "frames", "code", "assemble"])
    ap.add_argument("--topic", default=os.getenv("TOPIC", ""))
    ap.add_argument("--lang", default=os.getenv("VIDEO_LANG") or "en", choices=["bn", "en"])
    ap.add_argument("--audio", default=os.getenv("AUDIO_MODE") or "auto", choices=["auto", "song", "voice"])
    ap.add_argument("--out", default="outputs/run")
    a = ap.parse_args()
    out = Path(a.out)
    if a.step == "plan":
        from . import plan
        print(plan.make(a.topic.strip(), a.lang, a.audio, out)["title"])
    elif a.step == "frames":
        from . import frames
        frames.make(out)
    elif a.step == "code":
        from . import code
        code.make(out)
    else:
        from . import assemble
        print(assemble.make(out))


if __name__ == "__main__":
    main()
