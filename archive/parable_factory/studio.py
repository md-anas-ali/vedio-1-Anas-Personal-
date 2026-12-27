"""Pictures from the Antigravity agent instead of the Colab GPU: list what to draw, then check what was drawn."""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, features

from .frames import frame_paths

MIN_W, MIN_H = 720, 1280

STYLE = ("Vertical 9:16 portrait picture. 2D cut-out parable illustration, soft gradient sky, clean dark outlines, "
         "a white faceless jointed stickman, detailed layered environment, crisp high detail. ")
RULES = (" One single picture, no panels, no borders. Keep the top fifth calm sky. "
         "No text, no letters, no numbers, no captions, no watermark.")


def jobs(plan_dir: Path) -> Path:
    """One picture per shot. Each one refers to an earlier picture so the look stays the same."""
    path = plan_dir / "plan.json"
    plan = json.loads(path.read_text(encoding="utf-8"))
    for scene in plan["scenes"]:
        scene["panels"] = 1
    path.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    (plan_dir / "frames").mkdir(exist_ok=True)

    todo, first = [], None
    for i, scene in enumerate(plan["scenes"]):
        previous = None
        for shot, target in zip(scene["shots"], frame_paths(plan_dir, i, scene)):
            if previous:
                ref, how = previous, "Same camera, background, character and colors as the reference; now: "
            elif first:
                ref, how = first, "Same art style and character as the reference, in a new scene: "
            else:
                ref, how = None, ""
            todo.append({"file": target.as_posix(), "reference": ref,
                         "prompt": f"{STYLE}Character: {plan['character']}. {how}{shot}.{RULES}"})
            previous = target.as_posix()
            first = first or previous
    out = plan_dir / "image_jobs.json"
    out.write_text(json.dumps(todo, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def problems(plan_dir: Path) -> list[str]:
    plan = json.loads((plan_dir / "plan.json").read_text(encoding="utf-8"))
    found = []
    for i, scene in enumerate(plan["scenes"]):
        for f in frame_paths(plan_dir, i, scene):
            if not f.exists():
                found.append(f"{f.name}: missing")
                continue
            try:
                with Image.open(f) as im:
                    w, h = im.size
                    im.load()
            except OSError:
                found.append(f"{f.name}: not a readable image")
                continue
            if not 0.5 <= w / h <= 0.63:
                found.append(f"{f.name}: {w}x{h} is not vertical 9:16")
            elif w < MIN_W or h < MIN_H:
                found.append(f"{f.name}: {w}x{h} is too small (need {MIN_W}x{MIN_H} or more)")
    return found


def check(plan_dir: Path) -> None:
    plan = json.loads((plan_dir / "plan.json").read_text(encoding="utf-8"))
    text = json.dumps(plan, ensure_ascii=False)
    if any("\u0980" <= c <= "\u09ff" for c in text) and not features.check("raqm"):
        print("WARNING: Pillow has no raqm here, Bangla letters will join wrongly (on Windows add fribidi.dll).")
    found = problems(plan_dir)
    if found:
        raise SystemExit("Redraw these:\n" + "\n".join(found))
    print("All pictures are good.")
