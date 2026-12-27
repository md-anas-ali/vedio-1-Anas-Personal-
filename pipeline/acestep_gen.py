"""Run with the ACE-Step environment's Python: python acestep_gen.py ACE_DIR out/music.wav"""
import shutil
import sys
import tempfile
from pathlib import Path

from huggingface_hub import snapshot_download

ace, target = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
REV = "19671f406d603126926c1b7e2adc169acbcade22"  # ACE-Step/Ace-Step1.5
ck = ace / "checkpoints"
snapshot_download("ACE-Step/Ace-Step1.5", revision=REV, local_dir=ck, ignore_patterns=["acestep-5Hz-lm-1.7B/*"])
# The language model is not used (thinking=False). An empty placeholder stops ACE-Step from
# downloading it from the unpinned main branch.
lm = ck / "acestep-5Hz-lm-1.7B"
lm.mkdir(parents=True, exist_ok=True)
(lm / "model.safetensors").touch()

from acestep.handler import AceStepHandler  # noqa: E402
from acestep.inference import GenerationConfig, GenerationParams, generate_music  # noqa: E402
from acestep.llm_inference import LLMHandler  # noqa: E402

dit = AceStepHandler()
status, ok = dit.initialize_service(project_root=str(ace), config_path="acestep-v15-turbo", device="cpu")
if not ok:
    raise SystemExit(status)
params = GenerationParams(task_type="text2music", caption="calm hopeful instrumental, soft piano and warm pads",
                          lyrics="[Instrumental]", instrumental=True, duration=60, inference_steps=8,
                          thinking=False, seed=7)
with tempfile.TemporaryDirectory() as tmp:
    result = generate_music(dit, LLMHandler(), params,
                            GenerationConfig(batch_size=1, audio_format="wav", use_random_seed=False), save_dir=tmp)
    if not result.success:
        raise SystemExit(result.error)
    shutil.copy(result.audios[0]["path"], target)
