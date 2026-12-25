import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from stickman_factory.agents.idea_mixer import build_scene_spec
from stickman_factory.audio.mixer import mux_video, synth_bed_wav
from stickman_factory.qa.critic import evaluate_output
from stickman_factory.renderer.canvas_engine import render_frames


def _load_history(history_path: Path) -> dict:
    if not history_path.exists():
        return {"recent_archetypes": [], "recent_palettes": [], "recent_topic_hashes": [], "runs": []}
    return json.loads(history_path.read_text(encoding="utf-8"))


def _save_history(history_path: Path, data: dict) -> None:
    history_path.parent.mkdir(parents=True, exist_ok=True)
    history_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def cmd_run(root: Path) -> None:
    state_path = root / "state" / "history.json"
    history = _load_history(state_path)
    theme_hint = os.getenv("THEME_HINT", "")
    arch_override = os.getenv("ARCHETYPE_OVERRIDE", "auto")

    spec = build_scene_spec(root, history, theme_hint=theme_hint, archetype_override=arch_override)
    run_dir = root / "outputs" / spec["video_id"]
    frames_dir = run_dir / "frames"
    wav_path = run_dir / "bed.wav"
    out_mp4 = run_dir / "final.mp4"

    qa = {"passed": False, "reasons": ["not_run"]}
    for attempt in range(2):
        render_frames(spec, frames_dir)
        synth_bed_wav(wav_path, float(spec["duration_s"]))
        mux_video(frames_dir, wav_path, out_mp4, fps=int(spec.get("fps", 30)))
        qa = evaluate_output(frames_dir, out_mp4)
        qa["attempt"] = attempt + 1
        if qa["passed"]:
            break
        spec["duration_s"] = float(spec["duration_s"]) + 2.0

    (run_dir / "scene.json").write_text(json.dumps(spec, indent=2, ensure_ascii=False), encoding="utf-8")
    (run_dir / "qa_report.json").write_text(json.dumps(qa, indent=2, ensure_ascii=False), encoding="utf-8")

    history.setdefault("recent_archetypes", []).append(spec["archetype"])
    history["recent_archetypes"] = history["recent_archetypes"][-10:]
    history.setdefault("recent_palettes", []).append(spec["palette"]["bg_top"])
    history["recent_palettes"] = history["recent_palettes"][-10:]
    topic_hash = spec.get("seed_meta", {}).get("topic_hash", spec["video_id"])
    history.setdefault("recent_topic_hashes", []).append(topic_hash)
    history["recent_topic_hashes"] = history["recent_topic_hashes"][-50:]
    history.setdefault("runs", []).append({
        "video_id": spec["video_id"],
        "archetype": spec["archetype"],
        "passed": qa["passed"],
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })
    _save_history(state_path, history)
    print(json.dumps({"video_id": spec["video_id"], "archetype": spec["archetype"], "qa_passed": qa["passed"]}))


def main() -> None:
    parser = argparse.ArgumentParser(prog="stickman_factory")
    sub = parser.add_subparsers(dest="command", required=True)
    p_run = sub.add_parser("run")
    p_run.add_argument("--root", default="stickman_factory")
    args = parser.parse_args()
    if args.command == "run":
        cmd_run(Path(args.root))


if __name__ == "__main__":
    main()
