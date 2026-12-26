"""Builds a story: LLM writer when a key exists, otherwise the built-in combinatorial writer."""
from __future__ import annotations

import random

from ..render.worlds import WORLDS
from .lines import LABELS, LINES
from .memory import History

# (role, p0, p1, shot, label-key)
ARCS = {
    "classic": [("intro", -.16, 0, "medium", ""), ("work", 0, .42, "wide", ""), ("fail", .42, .18, "medium", ""),
                ("despair", .18, .18, "close", ""), ("insight", .18, .18, "close", ""), ("push", .18, .86, "medium", ""),
                ("triumph", .86, 1, "wide", "")],
    "cold_open": [("fail", .45, .15, "close", ""), ("despair", .15, .15, "medium", ""), ("intro", -.14, 0, "wide", "before"),
                  ("work", 0, .46, "medium", ""), ("insight", .2, .2, "close", "now"), ("push", .2, .9, "wide", ""),
                  ("triumph", .9, 1, "medium", "")],
    "days": [("intro", -.14, 0, "wide", "day1"), ("work", 0, .3, "medium", "day30"), ("fail", .3, .14, "close", ""),
             ("work", .14, .58, "wide", "day100"), ("insight", .58, .58, "close", ""), ("push", .58, .9, "medium", ""),
             ("triumph", .9, 1, "wide", "day365")],
    "contrast": [("intro", -.14, 0, "wide", ""), ("work", 0, .35, "wide", ""), ("fail", .35, .2, "wide", ""),
                 ("despair", .2, .2, "wide", "quit"), ("insight", .2, .2, "close", ""), ("push", .2, .7, "medium", ""), ("push", .7, .9, "close", ""),
                 ("triumph", .9, 1, "wide", "")],
    "quiet": [("despair", .1, .1, "close", ""), ("insight", .1, .1, "medium", ""), ("work", .1, .4, "wide", ""),
              ("work", .4, .66, "medium", ""), ("push", .66, .9, "close", ""), ("triumph", .9, 1, "wide", "")],
}
# role -> (time of day, storm strength, calm weathers). Fixed times keep one story: day, storm, night, sunrise.
MOOD = {"intro": ("dawn", .15, ["motes", "wind"]), "work": ("day", .25, ["motes", "wind"]),
        "fail": ("storm", 1.0, []), "despair": ("night", .4, ["fog", "motes"]),
        "insight": ("night", .2, ["motes", "fog"]), "push": ("dusk", .45, ["wind"]),
        "triumph": ("dawn", 0.0, ["motes"])}
TOPIC_WORLD = {"climb": ["পাহাড়", "চূড়া", "সাফল্য", "success", "mountain", "goal", "লক্ষ্য"],
               "boulder": ["দায়িত্ব", "চাপ", "বোঝা", "discipline", "pressure", "burden", "শৃঙ্খলা", "পরিশ্রম"],
               "wall": ["বাধা", "ভয়", "fear", "limit", "barrier", "break", "আত্মবিশ্বাস", "confidence"],
               "bridge": ["স্বপ্ন", "dream", "build", "career", "চাকরি", "ব্যবসা", "business", "habit", "অভ্যাস"],
               "lantern": ["একা", "আশা", "অন্ধকার", "alone", "hope", "lonely"],
               "dig": ["ধৈর্য", "patience", "money", "টাকা", "পড়াশোনা", "study", "skill", "হাল"],
               "sea": ["ঝড়", "বিপদ", "struggle", "life", "জীবন", "storm", "পরিবার"]}
THEMES = {"discipline": ["discipline", "শৃঙ্খলা", "অভ্যাস", "habit", "focus", "পড়"],
          "failure": ["fail", "ব্যর্থ", "হার", "পরাজয়"], "fear": ["fear", "ভয়", "confidence", "আত্মবিশ্বাস"],
          "patience": ["patience", "ধৈর্য", "late", "দেরি"], "alone": ["alone", "একা", "lonely"]}


def _match(topic: str, table: dict) -> str:
    t = topic.lower()
    for key, words in table.items():
        if any(w.lower() in t for w in words):
            return key
    return ""


def direction(rng: random.Random, history: History, roles: list, world: str = "") -> tuple[list, str]:
    """Time of day, weather and intensity per beat. Returns (moods, sky signature)."""
    moods, night = [], False
    bad = rng.choice(["rain", "snow"]) if world == "climb" else "rain"  # one kind of storm per video
    for role in roles:
        time, storm, calm = MOOD[role]
        if role == "push" and night:
            time = "night"  # no jumping back to evening after night has fallen
        if role in ("intro", "work"):
            night = False  # a new day (flashback or later date)
        night = night or time == "night"
        weather = bad if role == "fail" else rng.choice(calm)
        moods.append(dict(time=time, weather=weather, storm=storm if weather in ("rain", "wind") or storm >= .5 else storm * .5,
                          glory=1.0 if role == "triumph" else (0.25 if role == "push" else 0.0)))
    return moods, "-".join(m["time"][:3] + m["weather"][:2] for m in moods)


def _line(rng, history, lang, world, role, used: set) -> str:
    bank = LINES[lang]
    specific = bank.get(f"{world}.{role}", [])
    pool = [x for x in specific if x not in used]
    if not pool or rng.random() > 0.65:
        pool = [x for x in bank[role] + specific if x not in used]
    line = history.pick(rng, "lines", pool or bank[role])
    used.add(line)
    return line


def builtin_story(topic: str, lang: str, seed: int, history: History) -> dict:
    rng = random.Random(seed)
    world = _match(topic, TOPIC_WORLD) if topic else ""
    if not world or history.age("world", world) < 1:
        world = history.pick(rng, "world", sorted(WORLDS))
    arc = history.pick(rng, "arc", sorted(ARCS))
    theme = _match(topic, THEMES)
    for _ in range(12):
        used, beats = set(), []
        for role, p0, p1, shot, label in ARCS[arc]:
            line = _line(rng, history, lang, world, role, used)
            beats.append(dict(role=role, p0=p0, p1=p1, shot=shot, line=line, label=LABELS[lang].get(label, "") if label else ""))
        if theme:
            pool = LINES[lang].get(f"theme.{theme}", [])
            target = [b for b in beats if b["role"] in ("insight", "triumph")]
            if pool and target:
                rng.choice(target)["line"] = history.pick(rng, "lines", pool)
        if history.similarity([b["line"] for b in beats]) < 0.45:
            break
    title = topic.strip() or history.pick(rng, "title", LABELS[lang]["title"])
    return dict(title=title, topic=topic, world=world, arc=arc, lang=lang, seed=seed, beats=beats, source="builtin")


def finish(story: dict, history: History) -> dict:
    """Adds direction (sky/weather), contrast figure and title card to a story from either writer."""
    rng = random.Random(story["seed"] + 1)
    moods, sky = direction(rng, history, [b["role"] for b in story["beats"]], story["world"])
    for b, m in zip(story["beats"], moods):
        b.update(m)
    if story["arc"] == "contrast":
        stage = {"intro": "watch", "work": "watch", "fail": "watch", "despair": "sit"}
        left = False
        for b in story["beats"]:
            if story["world"] in ("sea", "bridge", "climb"):
                break  # no room for a second figure on a boat, plank or ledge
            if b["role"] in stage and not left:
                b["other"] = stage[b["role"]]
            elif b["role"] == "push" and not left:
                b["other"], left = "leave", True
    story["beats"][0]["title"] = story["title"][:48]
    story["sky"] = sky
    story["sky_end"] = story["beats"][-1]["time"]
    return story
