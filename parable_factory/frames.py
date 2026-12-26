"""Every picture is a Qwen-Image-Edit edit of the master reference (run on ComfyUI)."""
from __future__ import annotations

import io
import json
import os
import time
import urllib.parse
import urllib.request
import uuid
import zlib
from pathlib import Path

MASTER = Path("assets/reference/master.png")
LORA = "Qwen-Image-Edit-2511-Lightning-4steps-V1.0-bf16.safetensors"
W, H = 768, 1344

STYLE = ("Image 1 is the master style reference. Keep exactly its art style: 2D cut-out parable illustration, soft "
         "gradients, clean dark outlines, the same white jointed stickman design, detailed layered environment. ")
RULES = " Full vertical picture, one single panel. No text, no letters, no captions, no watermark."


def graph(unet: str, image1: str, image2: str | None, prompt: str, seed: int) -> dict:
    loader = ({"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": unet}} if unet.endswith(".gguf") else
              {"class_type": "UNETLoader", "inputs": {"unet_name": unet, "weight_dtype": "default"}})

    def encode(text):
        inputs = {"clip": ["2", 0], "vae": ["3", 0], "image1": ["7", 0], "prompt": text}
        if image2:
            inputs["image2"] = ["8", 0]
        return {"class_type": "TextEncodeQwenImageEditPlus", "inputs": inputs}

    def refs(node):
        return {"class_type": "FluxKontextMultiReferenceLatentMethod",
                "inputs": {"conditioning": [node, 0], "reference_latents_method": "index_timestep_zero"}}

    g = {
        "1": loader,
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": "qwen_2.5_vl_7b_fp8_scaled.safetensors", "type": "qwen_image"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "qwen_image_vae.safetensors"}},
        "4": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["1", 0], "lora_name": LORA, "strength_model": 1.0}},
        "5": {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["4", 0], "shift": 3.1}},
        "6": {"class_type": "CFGNorm", "inputs": {"model": ["5", 0], "strength": 1.0}},
        "7": {"class_type": "LoadImage", "inputs": {"image": image1}},
        "9": encode(prompt), "10": encode(""), "11": refs("9"), "12": refs("10"),
        "13": {"class_type": "EmptySD3LatentImage", "inputs": {"width": W, "height": H, "batch_size": 1}},
        "14": {"class_type": "KSampler", "inputs": {"model": ["6", 0], "positive": ["11", 0], "negative": ["12", 0],
               "latent_image": ["13", 0], "seed": seed, "steps": 4, "cfg": 1.0, "sampler_name": "euler",
               "scheduler": "simple", "denoise": 1.0}},
        "15": {"class_type": "VAEDecode", "inputs": {"samples": ["14", 0], "vae": ["3", 0]}},
        "16": {"class_type": "SaveImage", "inputs": {"images": ["15", 0], "filename_prefix": "parable"}},
    }
    if image2:
        g["8"] = {"class_type": "LoadImage", "inputs": {"image": image2}}
    return g


class Comfy:
    def __init__(self, url: str | None = None):
        self.url = (url or os.getenv("COMFYUI_URL") or "http://127.0.0.1:8188").rstrip("/")

    def _call(self, path: str, data: bytes | None = None, ctype: str = "application/json") -> bytes:
        req = urllib.request.Request(self.url + path, data=data, headers={"Content-Type": ctype})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read()
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"ComfyUI {path}: {exc.code} {exc.read()[:800]!r}") from None

    def upload(self, name: str, data: bytes) -> str:
        b = uuid.uuid4().hex
        body = io.BytesIO()
        body.write(f'--{b}\r\nContent-Disposition: form-data; name="image"; filename="{name}"\r\n'
                   'Content-Type: image/png\r\n\r\n'.encode() + data)
        body.write(f'\r\n--{b}\r\nContent-Disposition: form-data; name="overwrite"\r\n\r\ntrue\r\n--{b}--\r\n'.encode())
        return json.loads(self._call("/upload/image", body.getvalue(), f"multipart/form-data; boundary={b}"))["name"]

    def run(self, workflow: dict, timeout: int = 1800) -> bytes:
        pid = json.loads(self._call("/prompt", json.dumps({"prompt": workflow}).encode()))["prompt_id"]
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            item = json.loads(self._call(f"/history/{pid}")).get(pid)
            if item:
                if item.get("status", {}).get("status_str") == "error":
                    raise RuntimeError("ComfyUI failed: " + json.dumps(item["status"])[-1200:])
                for output in item.get("outputs", {}).values():
                    for img in output.get("images", []):
                        return self._call("/view?" + urllib.parse.urlencode(img))
            time.sleep(2)
        raise TimeoutError("ComfyUI did not finish in time")


def make(plan_dir: Path, comfy: Comfy | None = None, unet: str | None = None) -> None:
    from PIL import Image, ImageOps

    plan = json.loads((plan_dir / "plan.json").read_text(encoding="utf-8"))
    comfy = comfy or Comfy()
    unet = unet or json.loads(Path("/tmp/parable_model.json").read_text())["unet"]
    buf = io.BytesIO()
    ImageOps.fit(Image.open(MASTER).convert("RGB"), (W, H), Image.LANCZOS).save(buf, "PNG")
    master = comfy.upload("master.png", buf.getvalue())
    frames = plan_dir / "frames"
    frames.mkdir(exist_ok=True)
    seed = zlib.crc32(plan["title"].encode())
    for i, scene in enumerate(plan["scenes"]):
        previous = None
        for j, shot in enumerate(scene["shots"]):
            name = f"s{i:02d}_{j}.png"
            path = frames / name
            if not path.exists():  # resumable
                follow = ("Image 2 is the previous moment: keep its setting, camera and characters, change only: "
                          if previous else "Create a new scene: ")
                prompt = f"{STYLE}Character: {plan['character']}. {follow}{shot}.{RULES}"
                path.write_bytes(comfy.run(graph(unet, master, previous, prompt, seed + i)))
                print("frame", name, flush=True)
            previous = comfy.upload(name, path.read_bytes())
