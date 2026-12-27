"""Antigravity as picture director: it rewrites the shot descriptions that Qwen draws from.

Only the shot texts can change. If anything goes wrong the plan from FreeLLMAPI is kept as it is.
"""
import json
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ASK = """You are the picture director of a short 2D cut-out parable video. Read shots.json in this folder.
Rewrite every shot description in clear, concrete English for an image model: composition, positions, pose, objects,
light, weather. Keep the same character, setting and order, so the shots of one scene look continuous. Never ask for
text, letters, captions or split screens. Keep the top fifth of each picture calm sky.
Write the result to better.json as {"scenes": [["shot", "shot"], ...]} with exactly the same number of scenes and of
shots in each scene. Do nothing else."""


def apply(plan: dict, better: dict) -> dict:
    scenes, new = plan["scenes"], better["scenes"]
    if len(new) != len(scenes):
        raise ValueError("scene count changed")
    for scene, shots in zip(scenes, new):
        if not isinstance(shots, list) or len(shots) != len(scene["shots"]):
            raise ValueError("shot count changed")
        if not all(isinstance(s, str) and 0 < len(s.strip()) <= 800 for s in shots):
            raise ValueError("bad shot text")
    for scene, shots in zip(scenes, new):
        scene["shots"] = [s.strip() for s in shots]
    return plan


def main() -> int:
    path = Path(sys.argv[1] if len(sys.argv) > 1 else "outputs/run/plan.json")
    try:
        plan = json.loads(path.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as tmp:  # the agent sees only the shot texts
            brief = {"character": plan["character"], "scenes": [s["shots"] for s in plan["scenes"]]}
            Path(tmp, "shots.json").write_text(json.dumps(brief, ensure_ascii=False, indent=1), encoding="utf-8")
            agy = ["agy", "-p", ASK, "--add-dir", tmp, "--dangerously-skip-permissions"]
            if shutil.which("script"):  # agy -p can stay silent without a terminal
                agy = ["script", "-qec", shlex.join(agy), "/dev/null"]
            subprocess.run(agy, cwd=tmp, timeout=600, check=False)
            better = json.loads(Path(tmp, "better.json").read_text(encoding="utf-8"))
        plan = apply(plan, better)
        path.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
        print("\nAntigravity rewrote the shot descriptions")
    except Exception as exc:
        print(f"\n::warning::Antigravity step skipped, the original plan is used: {exc}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
