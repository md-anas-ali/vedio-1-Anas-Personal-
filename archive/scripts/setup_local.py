"""One-time setup on your own computer: Python packages and the FreeLLMAPI gateway."""
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GATEWAY = ROOT / "freellmapi"
COMMIT = "cba628f2630a9e99775bc6240f0ef9c7b7cda969"  # same as the GitHub workflow


def run(*args, cwd=ROOT):
    subprocess.run(args, cwd=cwd, check=True)


def main():
    missing = [t for t in ("git", "node", "npm", "ffmpeg", "ffprobe") if not shutil.which(t)]
    if missing:
        raise SystemExit("Install these first, then run again: " + ", ".join(missing))
    run(sys.executable, "-m", "pip", "install", "-r", "requirements.txt")
    if not (GATEWAY / "server/dist/index.js").exists():
        GATEWAY.mkdir(exist_ok=True)
        run("git", "init", "-q", cwd=GATEWAY)
        run("git", "fetch", "-q", "--depth", "1", "https://github.com/tashfeenahmed/freellmapi", COMMIT, cwd=GATEWAY)
        run("git", "checkout", "-q", "FETCH_HEAD", cwd=GATEWAY)
        npm = shutil.which("npm")  # npm.cmd on Windows
        run(npm, "ci", "--no-audit", "--no-fund", cwd=GATEWAY)
        run(npm, "run", "build", "-w", "server", cwd=GATEWAY)
    keys = ROOT / "keys.env"
    if not keys.exists():
        keys.write_text("GEMINI_API_KEY=\nGROQ_API_KEY=\nOPENROUTER_API_KEY=\nCEREBRAS_API_KEY=\nMISTRAL_API_KEY=\n",
                        encoding="utf-8")
    print("Done. Put at least one key in keys.env")


if __name__ == "__main__":
    main()
