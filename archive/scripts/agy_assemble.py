"""Final step: Antigravity builds outputs/run/final.mp4. If it cannot, the same command is run directly."""
import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from agy_direct import gateway_env  # noqa: E402
from parable_factory import plan  # noqa: E402

ASK = """Build the final video of this project: run `python -m parable_factory assemble` in {root} and wait for it.
It writes outputs/run/final.mp4. Do not edit any file and do not run anything else."""


def good(out: Path) -> bool:
    """A readable video as long as the plan says."""
    try:
        data = json.loads((out / "plan.json").read_text(encoding="utf-8"))
        want = sum(s["seconds"] for s in data["scenes"])
        return abs(plan.duration(out / "final.mp4") - want) < 0.5
    except Exception:
        return False


def main() -> int:
    out = Path("outputs/run")
    (out / "final.mp4").unlink(missing_ok=True)
    try:
        agy = ["agy", "-p", ASK.format(root=ROOT), "--add-dir", str(ROOT), "--dangerously-skip-permissions"]
        if shutil.which("script"):  # agy -p can stay silent without a terminal
            agy = ["script", "-qec", shlex.join(agy), "/dev/null"]
        subprocess.run(agy, env=gateway_env(dict(os.environ)), timeout=1500, check=False)
    except Exception as exc:
        print(f"\n::warning::Antigravity could not run: {exc}")
    if good(out):
        print("\nfinal.mp4 was built by Antigravity")
        return 0
    print("\n::warning::Antigravity made no good video, building it directly")
    return subprocess.call([sys.executable, "-m", "parable_factory", "assemble"])


if __name__ == "__main__":
    sys.exit(main())
