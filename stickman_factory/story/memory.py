"""Anti-repetition: remembers worlds, arcs, skies and lines, and prefers what was used longest ago."""
from __future__ import annotations

import json
import random
from pathlib import Path


class History:
    def __init__(self, path: Path):
        self.path = path
        try:
            self.runs = json.loads(path.read_text(encoding="utf-8")).get("videos", [])
        except (FileNotFoundError, json.JSONDecodeError):
            self.runs = []

    def age(self, key: str, value: str) -> int:
        """Videos since `value` was last used (large = never)."""
        for n, run in enumerate(reversed(self.runs)):
            v = run.get(key)
            if value == v or (isinstance(v, list) and value in v):
                return n
        return 10 ** 6

    def pick(self, rng: random.Random, key: str, options: list):
        ages = {o: self.age(key, str(o)) for o in options}
        best = max(ages.values())
        pool = [o for o in options if ages[o] >= min(best, max(1, len(options) * 2 // 3))]
        return rng.choice(pool)

    def similarity(self, lines: list) -> float:
        a, worst = set(lines), 0.0
        for run in self.runs[-40:]:
            b = set(run.get("lines", []))
            if a and b:
                worst = max(worst, len(a & b) / len(a | b))
        return worst

    def add(self, story: dict):
        self.runs.append(dict(world=story["world"], arc=story["arc"], sky=story["sky"], title=story["title"],
                              topic=story["topic"], music=story.get("music_style", ""), lines=[b["line"] for b in story["beats"]]))
        self.runs = self.runs[-200:]
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"videos": self.runs}, ensure_ascii=False, indent=1), encoding="utf-8")
