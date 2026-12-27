"""Download Qwen-Image-Edit-2511 (FP8 or GGUF, chosen by system RAM) plus text encoder, VAE and 4-step LoRA.

QWEN_QUANT = auto | fp8 | Q4_K_M | Q3_K_M | ... (any GGUF level in the repo)
"""
import json
import os
import sys
from pathlib import Path

from huggingface_hub import hf_hub_download, list_repo_files

GGUF_REPO = os.getenv("QWEN_GGUF_REPO") or "unsloth/Qwen-Image-Edit-2511-GGUF"
BASE = "Comfy-Org/Qwen-Image_ComfyUI"
FIXED = [  # repo, file, folder
    (BASE, "split_files/text_encoders/qwen_2.5_vl_7b_fp8_scaled.safetensors", "text_encoders"),
    (BASE, "split_files/vae/qwen_image_vae.safetensors", "vae"),
    ("lightx2v/Qwen-Image-Edit-2511-Lightning", "Qwen-Image-Edit-2511-Lightning-4steps-V1.0-bf16.safetensors", "loras"),
]


def quant() -> str:
    chosen = os.getenv("QWEN_QUANT") or "auto"
    if chosen != "auto":
        return chosen
    ram = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30
    return "fp8" if ram >= 40 else "Q4_K_M" if ram >= 20 else "Q3_K_M"


def fetch(repo: str, path: str, folder: Path) -> str:
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / Path(path).name
    if not target.exists():  # else: restored from the GitHub Release
        Path(hf_hub_download(repo, path, local_dir=folder / ".dl")).replace(target)
    print("ready:", target, flush=True)
    return target.name


def main() -> None:
    if sys.argv[1] == "--quant":
        print(quant())
        return
    models = Path(sys.argv[1])
    for repo, path, folder in FIXED:
        fetch(repo, path, models / folder)
    q = quant()
    if q == "fp8":
        name = fetch("Comfy-Org/Qwen-Image-Edit_ComfyUI",
                     "split_files/diffusion_models/qwen_image_edit_2511_fp8mixed.safetensors", models / "diffusion_models")
    elif have := sorted((models / "unet").glob(f"*{q}*.gguf")):
        name = have[0].name
    else:
        found = [f for f in list_repo_files(GGUF_REPO) if f.lower().endswith(".gguf") and q.lower() in f.lower()]
        if not found:
            sys.exit(f"no {q} GGUF in {GGUF_REPO}")
        name = fetch(GGUF_REPO, min(found, key=len), models / "unet")
    Path("/tmp/parable_model.json").write_text(json.dumps({"unet": name}))


if __name__ == "__main__":
    main()
