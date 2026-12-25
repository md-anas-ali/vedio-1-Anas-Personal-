import hashlib
import json
import random
from pathlib import Path

import jsonschema

from stickman_factory.agents.director_graph import run_director
from stickman_factory.services.memory import remember_title

EMOTIONS = ["discipline_vs_doubt", "boundaries", "obsession", "quiet_sacrifice", "betrayal_to_loyalty", "resilience"]
SETTINGS = ["brick_stairs", "split_cliff", "rail_switch", "frozen_lake", "forge_room", "canyon_bridge"]
TWISTS = ["last_step_reversal", "nobody_comes_then_all", "tool_breaks_at_peak", "role_swap_ending", "silent_return"]
ARCHETYPES = ["climb", "split_level", "switch_dilemma", "cross_section", "duel", "bridge_crowd"]

PALETTES = [
    {"bg_top": "#121324", "bg_bottom": "#251c3d", "hero": "#f4f4f6", "rival": "#8b5cf6", "accent": "#f59e0b"},
    {"bg_top": "#0f172a", "bg_bottom": "#1e293b", "hero": "#f8fafc", "rival": "#ef4444", "accent": "#38bdf8"},
    {"bg_top": "#1b1612", "bg_bottom": "#3b2a1a", "hero": "#fef3c7", "rival": "#57534e", "accent": "#f97316"},
    {"bg_top": "#0b1d26", "bg_bottom": "#16384a", "hero": "#ecfeff", "rival": "#64748b", "accent": "#eab308"},
]


SCHEMA_PATH = Path(__file__).resolve().parent.parent / "schemas" / "scene.schema.json"


def _finalize_spec(spec: dict, video_id: str, archetype: str, palette: dict, seed_info: dict) -> dict:
    spec.update(video_id=video_id, archetype=archetype, palette=palette, aspect="9:16", fps=30, seed_meta=seed_info)
    spec["duration_s"] = min(40.0, max(28.0, float(spec.get("duration_s", 30.0))))
    scenes = spec.get("scenes")
    if not isinstance(scenes, list) or len(scenes) < 3:
        raise ValueError("LLM returned fewer than 3 scenes")
    step = spec["duration_s"] / len(scenes)
    for i, scene in enumerate(scenes):
        scene.update(id=f"s{i + 1}", start_s=round(i * step, 2), end_s=round((i + 1) * step, 2))
    jsonschema.validate(spec, json.loads(SCHEMA_PATH.read_text(encoding="utf-8")))
    return spec


def build_scene_spec(root: Path, history: dict, theme_hint: str = "", archetype_override: str = "auto") -> dict:
    recent_arch = history.get("recent_archetypes", [])
    recent_hashes = set(history.get("recent_topic_hashes", []))
    recent_palettes = history.get("recent_palettes", [])

    if archetype_override in ARCHETYPES:
        archetype = archetype_override
    else:
        candidates = [a for a in ARCHETYPES if a not in recent_arch[-3:]] or ARCHETYPES
        archetype = random.choice(candidates)

    palette_candidates = [p for p in PALETTES if p.get("bg_top") not in recent_palettes[-2:]] or PALETTES
    palette = random.choice(palette_candidates)

    for _ in range(12):
        emotion = random.choice(EMOTIONS)
        setting = random.choice(SETTINGS)
        twist = random.choice(TWISTS)
        sig = f"{emotion}|{setting}|{twist}|{theme_hint.strip().lower()}"
        topic_hash = hashlib.sha256(sig.encode("utf-8")).hexdigest()[:12]
        if topic_hash not in recent_hashes:
            break

    seed_info = {"emotion": emotion, "setting": setting, "twist": twist, "theme_hint": theme_hint, "topic_hash": topic_hash}
    spec = run_director(seed_info, archetype)
    spec = _finalize_spec(spec, f"sm_{topic_hash}", archetype, palette, seed_info)
    remember_title(str(spec.get("title", "")))
    return spec
