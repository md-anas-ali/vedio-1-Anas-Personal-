#!/usr/bin/env bash
# Install ACE-Step 1.5 (v0.1.8) for CPU into its own environment: bash pipeline/acestep_setup.sh DIR
set -euo pipefail
dir="$1"
git init -q "$dir"
git -C "$dir" fetch -q --depth 1 https://github.com/ace-step/ACE-Step-1.5 dce621408bee8c31b4fcf4811682eb9359e1bc94
git -C "$dir" checkout -q FETCH_HEAD
python -m venv "$dir/.venv"
py="$dir/.venv/bin/python"
"$py" -m pip install -q torch==2.10.0 torchvision==0.25.0 torchaudio==2.10.0 torchcodec==0.10.0 \
  --index-url https://download.pytorch.org/whl/cpu
# Upstream pins CUDA builds of torch; take every other dependency from its pyproject.
"$py" - "$dir" <<'PY' > "$dir/cpu-requirements.txt"
import re, sys, tomllib
deps = tomllib.load(open(sys.argv[1] + "/pyproject.toml", "rb"))["project"]["dependencies"]
skip = re.compile(r"^(torch(vision|audio|codec)?(?![a-z])|mlx|nano-vllm)")
print("\n".join(d for d in deps if not skip.match(d)))
PY
"$py" -m pip install -q -r "$dir/cpu-requirements.txt"
"$py" -m pip install -q --no-deps -e "$dir"
