#!/usr/bin/env bash
# GPU node setup (runs inside job 3 on the Colab runner):
# VRAM check -> system packages -> ComfyUI + ComfyUI-GGUF -> Qwen-Image-Edit models -> start ComfyUI.
# Runner registration is done by scripts/connect_gpu_runner.py; the VM is released by colab_keepalive.py.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DIR="${COMFYUI_DIR:-$HOME/ComfyUI}"
MIN_VRAM_GB="${MIN_VRAM_GB:-14}"
SUDO=""; [ "$(id -u)" -ne 0 ] && SUDO="sudo"

VRAM_MB=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits | sort -nr | head -1 | tr -d ' ')
echo "VRAM: ${VRAM_MB} MB"
[ "$VRAM_MB" -ge $((MIN_VRAM_GB * 1024)) ] || { echo "ERROR: need ${MIN_VRAM_GB} GB VRAM"; exit 1; }

$SUDO apt-get update -qq
$SUDO apt-get install -y -qq git curl >/dev/null

[ -f "$DIR/main.py" ] || git clone --depth 1 ${COMFYUI_REF:+--branch "$COMFYUI_REF"} https://github.com/comfyanonymous/ComfyUI "$DIR"
[ -d "$DIR/custom_nodes/ComfyUI-GGUF" ] || git clone --depth 1 https://github.com/city96/ComfyUI-GGUF "$DIR/custom_nodes/ComfyUI-GGUF"
# keep the CUDA torch that Colab already ships
grep -vE '^(torch|torchvision|torchaudio)([<>=~ ]|$)' "$DIR/requirements.txt" > /tmp/comfy-req.txt
python3 -m pip install -q -r /tmp/comfy-req.txt -r "$DIR/custom_nodes/ComfyUI-GGUF/requirements.txt" huggingface_hub

# models: GitHub Release first, Hugging Face only for what is missing
MODELS="${MODELS_DIR:-$HOME/parable-models}"
mkdir -p "$MODELS"
if [ -n "${GITHUB_TOKEN:-}" ]; then
  SKIP="unet/"; [ "$(python3 "$ROOT/gpu_infra/models.py" --quant)" != "fp8" ] && SKIP="diffusion_models/"
  python3 "$ROOT/gpu_infra/release_sync.py" restore --tag "${MODEL_TAG:-model-cache-v1}" --dest "$MODELS" --skip "$SKIP" \
    || echo "::warning::Release restore failed; downloading from Hugging Face"
fi
python3 "$ROOT/gpu_infra/models.py" "$MODELS"
printf 'parable:\n  base_path: %s\n  unet: unet\n  diffusion_models: diffusion_models\n  text_encoders: text_encoders\n  vae: vae\n  loras: loras\n' "$MODELS" > /tmp/model_paths.yaml
unset GITHUB_TOKEN   # ComfyUI and custom nodes never see it

RAM_GB=$(awk '/MemTotal/ {print int($2/1048576)}' /proc/meminfo)
FLAGS=""; [ "$RAM_GB" -lt 20 ] && FLAGS="--cache-none"
# RUNNER_TRACKING_ID="" stops the Actions runner from killing ComfyUI when this step ends
RUNNER_TRACKING_ID="" nohup python3 "$DIR/main.py" --listen 127.0.0.1 --port 8188 --extra-model-paths-config /tmp/model_paths.yaml $FLAGS > /tmp/comfyui.log 2>&1 &
for _ in $(seq 1 120); do
  curl -sf http://127.0.0.1:8188/system_stats >/dev/null && { echo "ComfyUI ready"; exit 0; }
  sleep 3
done
tail -50 /tmp/comfyui.log; echo "ERROR: ComfyUI did not start"; exit 1
