"""Draw the pictures of outputs/run/image_jobs.json with the Antigravity CLI, one `agy -p` call per picture."""
import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from parable_factory import studio  # noqa: E402

ASK = """Make exactly one picture with your generate_image tool.
Prompt for the tool (use it unchanged): {prompt}
{reference}Vertical 9:16, highest size available.
Then save the result as a real PNG at this path: {file}
Never draw with code or SVG, never use a placeholder or a web picture, never resize, pad or stretch to change the
shape. Do not touch any other project file. If generate_image is not available or fails, say why and stop."""


def command(job: dict) -> list[str]:
    ref = f"Pass this file to the tool as the input image: {Path(job['reference']).resolve()}\n" if job["reference"] else ""
    text = ASK.format(prompt=job["prompt"], reference=ref, file=Path(job["file"]).resolve())
    agy = ["agy", "-p", text, "--add-dir", str(Path.cwd()), "--dangerously-skip-permissions"]
    if shutil.which("script"):  # agy -p can stay silent without a terminal
        return ["script", "-qec", shlex.join(agy), "/dev/null"]
    return agy


def check_one(path: Path) -> None:
    from PIL import Image

    with Image.open(path) as im:
        w, h = im.size
    if not (0.5 <= w / h <= 0.63 and w >= studio.MIN_W and h >= studio.MIN_H):
        path.unlink()
        raise ValueError(f"{w}x{h}, need vertical 9:16 of at least {studio.MIN_W}x{studio.MIN_H}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="outputs/run")
    ap.add_argument("--limit", type=int, default=0, help="draw only this many (0 = all)")
    ap.add_argument("--max-images", type=int, default=40, help="refuse a plan that needs more pictures")
    a = ap.parse_args()
    jobs = json.loads((Path(a.out) / "image_jobs.json").read_text(encoding="utf-8"))
    if len(jobs) > a.max_images and not a.limit:
        raise SystemExit(f"{len(jobs)} pictures needed, more than the limit {a.max_images}")
    todo = jobs[:a.limit] if a.limit else jobs
    for n, job in enumerate(todo, 1):
        target = Path(job["file"])
        for attempt in (1, 2):
            if target.exists():
                break
            try:
                subprocess.run(command(job), timeout=420, check=False)
                if not target.exists():
                    raise ValueError("agy made no file")
                check_one(target)
            except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
                print(f"\n{target.name}: attempt {attempt} failed: {exc}", flush=True)
        if not target.exists():
            raise SystemExit(f"stopped at picture {n} of {len(todo)}")
        print(f"\npicture {n}/{len(todo)} ok: {target.name}", flush=True)


if __name__ == "__main__":
    main()
