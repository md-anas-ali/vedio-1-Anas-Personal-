"""The scene language (version 2): what an AI may write, and a checker that explains every mistake.

Standard library only, so pasted JSON can be checked before anything heavy is installed.
"""
from __future__ import annotations

import json
import math
import re

W, H, GROUND = 1080, 1920, 1350
ID = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,23}$")
COLOR = re.compile(r"^#([0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
ENGLISH = re.compile(r"^[\x20-\x7e\u2018\u2019\u201c\u201d\u2013\u2014\u2026]*$")

SHAPES = {  # type: required numbers
    "rect": ("x", "y", "w", "h"), "circle": ("x", "y", "r"), "ellipse": ("x", "y", "w", "h"),
    "line": ("x1", "y1", "x2", "y2"), "poly": (), "path": (), "text": ("x", "y", "size"), "group": (),
}
SHAPE_KEYS = {"type", "fill", "stroke", "width", "opacity", "rot", "x", "y", "w", "h", "r", "x1", "y1", "x2", "y2",
              "points", "d", "text", "size", "parts", "anim", "repeat", "glow", "closed"}
ANIMS = ("spin", "sway", "bob", "pulse", "blink", "drift", "flicker", "wave")

MOVES = ("walk", "run", "sneak", "jump", "climb", "swim", "fly")          # need "to"
POSES = ("stand", "sit", "kneel", "crouch", "lie", "fall", "get_up")
GESTURES = ("wave", "cheer", "raise", "sad", "think", "nod", "shrug", "dance", "point", "look", "kick", "punch", "reach")
HANDLING = ("pick_up", "put_down", "throw", "drop", "push", "pull")       # need "item" (not drop/put_down/throw)
EXTRAS = ("face", "mood", "say", "emote", "show", "hide")
ACTOR_DO = MOVES + POSES + GESTURES + HANDLING + EXTRAS
ITEM_DO = ("move", "fall", "spin", "rotate", "grow", "shake", "break", "float", "show", "hide")
FX_DO = ("keyword", "burst", "flash")
MOODS = ("neutral", "happy", "sad", "surprised", "determined", "angry", "scared", "sleepy")
WEATHER = ("rain", "snow", "stars", "clouds", "fog", "leaves", "bubbles", "embers", "dust", "confetti", "lightning")
TRANSITIONS = ("fade", "cut", "wipe")
EVENT_KEYS = {"at", "do", "who", "item", "to", "dur", "text", "color", "x", "y", "arc", "value", "height"}


def norm(word: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(word).lower())


def word_index(line: str, at: str):
    """'fall' = first time the word is spoken, 'fall#2' = second time. None if it is not in the line."""
    word, _, nth = str(at).partition("#")
    hits = [i for i, w in enumerate(line.split()) if norm(w) == norm(word)]
    n = int(nth) if nth.isdigit() else 1
    return hits[n - 1] if norm(word) and 0 < n <= len(hits) else None


_PATH = re.compile(r"[MmLlHhVvCcQqZz]|-?(?:\d+\.?\d*|\.\d+)(?:e-?\d+)?")
_ARGS = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "Q": 4, "Z": 0}


def path_commands(d: str) -> list:
    """SVG path text -> [(letter, [absolute numbers])]. Only M L H V C Q Z."""
    if re.sub(r"[\s,]", "", _PATH.sub("", d)):
        raise ValueError("path 'd' may use only M L H V C Q Z and numbers (no arcs, S or T)")
    tokens, out, i, cmd, cur, begin = _PATH.findall(d), [], 0, "", [0.0, 0.0], [0.0, 0.0]
    while i < len(tokens):
        if tokens[i].isalpha():
            cmd = tokens[i]
            i += 1
        elif not cmd or cmd.upper() == "Z":
            raise ValueError("path 'd' must start with M")
        key, rel = cmd.upper(), cmd.islower()
        if key == "Z":
            out.append(("Z", []))
            cur = list(begin)
            continue
        n = _ARGS[key]
        if i + n > len(tokens) or any(t.isalpha() for t in tokens[i:i + n]):
            raise ValueError(f"path command {cmd} is missing numbers")
        nums = [float(t) for t in tokens[i:i + n]]
        i += n
        if key == "H":
            nums, key = [nums[0] + (cur[0] if rel else 0), cur[1]], "L"
        elif key == "V":
            nums, key = [cur[0], nums[0] + (cur[1] if rel else 0)], "L"
        elif rel:
            nums = [v + cur[j % 2] for j, v in enumerate(nums)]
        out.append((key, nums))
        cur = nums[-2:]
        if key == "M":
            begin, cmd = list(cur), "l" if rel else "L"
    if not out or out[0][0] != "M":
        raise ValueError("path 'd' must start with M")
    return out


def load(text: str) -> dict:
    """Read JSON out of a chat answer: code fences, comments before it and trailing commas are tolerated."""
    a, b = text.find("{"), text.rfind("}")
    if a < 0 or b < a:
        raise ValueError("no JSON object found")
    body = text[a:b + 1]
    body = re.sub(r'("(?:\\.|[^"\\])*")|,(?=\s*[}\]])', lambda m: m.group(1) or "", body)
    try:
        return json.loads(body)
    except json.JSONDecodeError as exc:
        near = body[max(0, exc.pos - 60):exc.pos + 40].replace("\n", " ")
        raise ValueError(f"broken JSON: {exc.msg} near: ...{near}...") from None


def _point(v) -> bool:
    return isinstance(v, list) and len(v) == 2 and all(
        isinstance(n, (int, float)) and math.isfinite(n) and -3000 <= n <= 4000 for n in v)


class Checker:
    def __init__(self):
        self.errors: list[str] = []

    def bad(self, where: str, message: str) -> None:
        self.errors.append(f"{where}: {message}")

    def num(self, obj: dict, key: str, where: str, lo: float, hi: float, required=False):
        if key not in obj:
            if required:
                self.bad(where, f"'{key}' is required")
            return None
        v = obj[key]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not lo <= v <= hi:
            self.bad(where, f"'{key}' must be a number from {lo} to {hi}, got {v!r}")
            return None
        return v

    def color(self, v, where: str, key: str) -> None:
        if v is not None and not (isinstance(v, str) and (v == "none" or COLOR.match(v))):
            self.bad(where, f"'{key}' must be a color like #ff8800 (or 'none'), got {v!r}")

    def dicts(self, value, where: str, limit: int) -> list:
        if value is None:
            return []
        if not isinstance(value, list) or len(value) > limit or not all(isinstance(x, dict) for x in value):
            self.bad(where, f"must be a list of at most {limit} JSON objects")
            return []
        return value

    def keys(self, obj: dict, allowed: set, where: str) -> None:
        extra = sorted(set(obj) - allowed)
        if extra:
            self.bad(where, f"unknown key(s) {extra}; allowed: {sorted(allowed)}")

    def parts(self, parts, where: str, depth=0) -> int:
        count = 0
        for i, s in enumerate(self.dicts(parts, where, 80)):
            at = f"{where}[{i}]"
            kind = s.get("type")
            if not isinstance(kind, str) or kind not in SHAPES:
                self.bad(at, f"'type' must be one of {list(SHAPES)}")
                continue
            self.keys(s, SHAPE_KEYS, at)
            for key in SHAPES[kind]:
                self.num(s, key, at, -4000, 4000, required=True)
            for key in ("fill", "stroke"):
                self.color(s.get(key), at, key)
            self.num(s, "width", at, 0, 200)
            self.num(s, "opacity", at, 0, 1)
            self.num(s, "rot", at, -3600, 3600)
            self.num(s, "glow", at, 0, 150)
            self.num(s, "r", at, -4000, 4000)
            for key in ("x", "y"):
                self.num(s, key, at, -4000, 4000)
            if kind == "poly":
                pts = s.get("points")
                if not (isinstance(pts, list) and 2 <= len(pts) <= 60 and all(
                        isinstance(p, list) and len(p) == 2 and all(isinstance(v, (int, float)) for v in p) for p in pts)):
                    self.bad(at, "'points' must be 2 to 60 [x,y] pairs")
            if kind == "path":
                try:
                    path_commands(str(s.get("d", ""))[:3000])
                except ValueError as exc:
                    self.bad(at, str(exc))
            if kind == "text" and not (isinstance(s.get("text"), str) and len(s["text"]) <= 24 and ENGLISH.match(s["text"])):
                self.bad(at, "'text' must be short English (24 characters at most)")
            if kind == "group":
                if depth >= 3:
                    self.bad(at, "groups may be nested 3 deep at most")
                else:
                    count += self.parts(s.get("parts"), at + ".parts", depth + 1)
            anim = s.get("anim")
            if anim is not None:
                if not (isinstance(anim, dict) and anim.get("type") in ANIMS):
                    self.bad(at, f"'anim' must be {{\"type\": one of {list(ANIMS)}, \"speed\": 1, \"amount\": 10}}")
                else:
                    self.num(anim, "speed", at + ".anim", -20, 20)
                    self.num(anim, "amount", at + ".anim", -500, 500)
            rep = s.get("repeat")
            copies = 1
            if rep is not None:
                if not isinstance(rep, dict) or not isinstance(rep.get("count"), int) or not 1 <= rep["count"] <= 60:
                    self.bad(at, "'repeat' must be {\"count\": 1-60, \"dx\": 0, \"dy\": 0}")
                else:
                    copies = rep["count"]
                    self.num(rep, "dx", at + ".repeat", -2000, 2000)
                    self.num(rep, "dy", at + ".repeat", -2000, 2000)
            count += copies
        return count

    def thing(self, t: dict, where: str, objects: dict) -> None:
        """A placed object: either 'use' a defined object or give its own 'parts'."""
        self.keys(t, {"id", "use", "parts", "x", "y", "scale", "rot", "flip", "depth", "front", "hidden"}, where)
        if "use" in t:
            if not isinstance(t["use"], str) or t["use"] not in objects:
                self.bad(where, f"'use' names '{t['use']}', which is not in 'objects' {sorted(objects)}")
        elif "parts" in t:
            self.parts(t["parts"], where + ".parts")
        else:
            self.bad(where, "needs 'use' or 'parts'")
        self.num(t, "x", where, -1500, 2600, required=True)
        if t.get("y") != "ground":
            self.num(t, "y", where, -1500, 2600)
        self.num(t, "scale", where, 0.1, 6)
        self.num(t, "rot", where, -360, 360)
        self.num(t, "depth", where, 0, 1.5)


def check(data) -> list[str]:
    """Every problem found, in words an AI can act on. An empty list means the video can be rendered."""
    try:
        return _check(data)
    except (TypeError, ValueError, KeyError, AttributeError, OverflowError) as exc:
        return [f"root: a value has the wrong JSON type ({exc}); follow the guide's types exactly"]


def _check(data) -> list[str]:
    c = Checker()
    if not isinstance(data, dict):
        return ["root: must be a JSON object"]
    c.keys(data, {"version", "title", "objects", "cast", "scenes"}, "root")
    if data.get("version") != 2:
        c.bad("root", "'version' must be 2")
    title = data.get("title")
    if not (isinstance(title, str) and 0 < len(title) <= 40 and ENGLISH.match(title)):
        c.bad("title", "must be English, 1 to 40 characters")

    objects = data.get("objects") or {}
    if not isinstance(objects, dict) or len(objects) > 40:
        c.bad("objects", "must be a JSON object with at most 40 entries")
        objects = {}
    for name, obj in objects.items():
        if not ID.match(name) or not isinstance(obj, dict):
            c.bad(f"objects.{name}", "name must be letters/digits/_ and the value {\"parts\": [...]}")
            continue
        c.keys(obj, {"parts", "grip"}, f"objects.{name}")
        grip = obj.get("grip")
        if grip is not None and not _point(grip):
            c.bad(f"objects.{name}", "'grip' must be [x, y]")
        total = c.parts(obj.get("parts"), f"objects.{name}.parts")
        if not total:
            c.bad(f"objects.{name}", "has no shapes")
        if total > 250:
            c.bad(f"objects.{name}", "draws more than 250 shapes")

    cast = data.get("cast") or {}
    if not isinstance(cast, dict) or len(cast) > 12:
        c.bad("cast", "must be a JSON object with at most 12 characters")
        cast = {}
    for name, who in cast.items():
        at = f"cast.{name}"
        if not ID.match(name) or not isinstance(who, dict):
            c.bad(at, "must be a JSON object")
            continue
        c.keys(who, {"ink", "skin", "scale", "head", "body"}, at)
        c.color(who.get("ink"), at, "ink")
        c.color(who.get("skin"), at, "skin")
        c.num(who, "scale", at, 0.3, 2.5)
        c.parts(who.get("head"), at + ".head")
        c.parts(who.get("body"), at + ".body")

    scenes = c.dicts(data.get("scenes"), "scenes", 12)
    if not 6 <= len(scenes) <= 12:
        c.bad("scenes", f"need 6 to 12 scenes, got {len(scenes)}")
    total_words = 0
    for i, s in enumerate(scenes):
        total_words += check_scene(c, s, f"scenes[{i}]", objects, cast)
    if scenes and not 100 <= total_words <= 135:
        c.bad("scenes", f"the lines have {total_words} words in total; they must have 100 to 135 (about 50 seconds)")
    return c.errors


def check_scene(c: Checker, s: dict, at: str, objects: dict, cast: dict) -> int:
    c.keys(s, {"line", "sky", "ground", "backdrop", "items", "actors", "events", "weather", "camera", "transition",
               "gravity", "darkness"}, at)
    line = s.get("line")
    if not (isinstance(line, str) and line.split() and ENGLISH.match(line)):
        c.bad(at, "'line' must be one English sentence")
        line = ""
    words = len(line.split())
    if words > 24:
        c.bad(at, f"'line' has {words} words; 24 at most")
    sky = s.get("sky")
    if not (isinstance(sky, list) and 1 <= len(sky) <= 4 and all(isinstance(x, str) and COLOR.match(x) for x in sky)):
        c.bad(at, "'sky' must be 1 to 4 colors, top to bottom")
    ground = s.get("ground")
    if ground is not None:
        if not isinstance(ground, dict):
            c.bad(at, "'ground' must be {\"color\": \"#..\", \"y\": 1350} or null")
        else:
            c.keys(ground, {"color", "y", "edge"}, at + ".ground")
            c.color(ground.get("color"), at + ".ground", "color")
            c.color(ground.get("edge"), at + ".ground", "edge")
            c.num(ground, "y", at + ".ground", 900, 1450)
    if s.get("transition", "fade") not in TRANSITIONS:
        c.bad(at, f"'transition' must be one of {list(TRANSITIONS)}")
    c.num(s, "gravity", at, 0.1, 3)
    c.num(s, "darkness", at, 0, 0.8)

    for k, t in enumerate(c.dicts(s.get("backdrop"), at + ".backdrop", 40)):
        c.thing(t, f"{at}.backdrop[{k}]", objects)

    ids: dict[str, str] = {}
    items = c.dicts(s.get("items"), at + ".items", 20)
    actors = c.dicts(s.get("actors"), at + ".actors", 6)
    for kind, group in (("item", items), ("actor", actors)):
        for k, t in enumerate(group):
            where = f"{at}.{kind}s[{k}]"
            name = t.get("id")
            if not (isinstance(name, str) and ID.match(name)):
                c.bad(where, "needs an 'id' (letters/digits/_)")
                continue
            if name in ids:
                c.bad(where, f"id '{name}' is used twice in this scene")
            ids[name] = kind
            if kind == "item":
                c.thing(t, where, objects)
            else:
                c.keys(t, {"id", "x", "y", "face", "mood", "pose", "holds", "hidden"}, where)
                if name not in cast:
                    c.bad(where, f"'{name}' is not in 'cast' {sorted(cast)}")
                c.num(t, "x", where, -900, 2000, required=True)
                if t.get("y") != "ground":
                    c.num(t, "y", where, 0, 1900)
                if t.get("face", "right") not in ("left", "right"):
                    c.bad(where, "'face' must be 'left' or 'right'")
                if t.get("mood", "neutral") not in MOODS:
                    c.bad(where, f"'mood' must be one of {list(MOODS)}")
                if t.get("pose", "stand") not in ("stand", "sit", "kneel", "crouch", "lie"):
                    c.bad(where, "'pose' must be stand, sit, kneel, crouch or lie")

    holding = {}
    for k, a in enumerate(actors):
        if "holds" in a:
            if ids.get(str(a["holds"])) != "item":
                c.bad(f"{at}.actors[{k}]", f"'holds' must name an item id of this scene, got {a['holds']!r}")
            else:
                holding[a.get("id")] = a["holds"]

    events = c.dicts(s.get("events"), at + ".events", 40)
    timed = []
    for k, e in enumerate(events):
        where = f"{at}.events[{k}]"
        c.keys(e, EVENT_KEYS, where)
        when = e.get("at", 0)
        order = 0.0
        if isinstance(when, str):
            index = word_index(line, when)
            if index is None:
                c.bad(where, f"'at' word '{when}' is not in this scene's line: \"{line}\"")
            else:
                order = (index + 0.5) * 0.4
        else:
            order = c.num(e, "at", where, 0, 12) or 0.0
        timed.append((order, k, e, where))
        c.num(e, "dur", where, 0.1, 12)
        for key, lo, hi in (("x", -1500, 2600), ("y", -500, 2400), ("arc", -1500, 1500), ("height", 0, 900)):
            c.num(e, key, where, lo, hi)
        if e.get("to") is not None and not (_point(e["to"]) or (
                isinstance(e["to"], (int, float)) and -900 <= e["to"] <= 2400)):
            c.bad(where, "'to' must be an x number or [x, y]")
        c.color(e.get("color"), where, "color")

    for _, _, e, where in sorted(timed, key=lambda x: x[:2]):
        do, who = e.get("do"), e.get("who")
        if who is not None:
            if ids.get(str(who)) != "actor":
                c.bad(where, f"'who' must be an actor id of this scene, got {who!r}")
                continue
            if do not in ACTOR_DO:
                c.bad(where, f"actor 'do' must be one of {list(ACTOR_DO)}, got {do!r}")
                continue
            item = e.get("item")
            if item is not None and ids.get(str(item)) != "item":
                c.bad(where, f"'item' must be an item id of this scene, got {item!r}")
                continue
            if do in MOVES:
                to = e.get("to")
                numbers = to if isinstance(to, list) else [to]
                if not (1 <= len(numbers) <= 2 and all(isinstance(v, (int, float)) and -900 <= v <= 2400 for v in numbers)):
                    c.bad(where, f"'{do}' needs 'to': an x number or [x, y]")
            elif do in ("pick_up", "push", "pull"):
                if item is None:
                    c.bad(where, f"'{do}' needs 'item'")
                elif do == "pick_up":
                    if item in holding.values():
                        c.bad(where, f"'{item}' is already held")
                    holding[who] = item
                elif not isinstance(e.get("to"), (int, float)):
                    c.bad(where, f"'{do}' needs 'to': the x where the item ends up")
            elif do in ("put_down", "throw", "drop"):
                if who not in holding:
                    c.bad(where, f"'{who}' holds nothing; pick_up (or actor 'holds') must come before '{do}'")
                holding.pop(who, None)
                to = e.get("to")
                if do == "throw" and not (isinstance(to, list) and len(to) == 2
                                          and all(isinstance(v, (int, float)) for v in to)):
                    c.bad(where, "'throw' needs 'to': [x, y]")
            elif do == "mood" and e.get("value") not in MOODS:
                c.bad(where, f"'value' must be one of {list(MOODS)}")
            elif do == "face" and e.get("value") not in ("left", "right"):
                c.bad(where, "'value' must be 'left' or 'right'")
            elif do in ("say", "emote"):
                text = e.get("text")
                if not (isinstance(text, str) and 0 < len(text) <= 24 and ENGLISH.match(text)):
                    c.bad(where, f"'{do}' needs short 'text' (24 characters at most)")
            elif do in ("point", "look", "reach") and not (item is not None or _point(e.get("to"))):
                c.bad(where, f"'{do}' needs 'to': [x, y] or 'item'")
        elif "item" in e:
            if ids.get(str(e["item"])) != "item":
                c.bad(where, f"'item' must be an item id of this scene, got {e['item']!r}")
            elif do not in ITEM_DO:
                c.bad(where, f"item 'do' must be one of {list(ITEM_DO)}, got {do!r}")
            elif do == "move" and not _point(e.get("to")):
                c.bad(where, "'move' needs 'to': [x, y]")
            elif do in ("rotate", "grow", "spin") and not (
                    isinstance(e.get("value", 180 if do == "spin" else None), (int, float))):
                c.bad(where, f"'{do}' needs a number 'value' ({'degrees' if do == 'rotate' else 'new scale'})")
        elif do not in FX_DO:
            c.bad(where, f"an event without 'who' or 'item' must have 'do' in {list(FX_DO)}, got {do!r}")
        elif do == "keyword" and not (isinstance(e.get("text"), str) and 0 < len(e["text"]) <= 18
                                      and ENGLISH.match(e["text"])):
            c.bad(where, "'keyword' needs 'text' (18 characters at most)")

    for k, w in enumerate(c.dicts(s.get("weather"), at + ".weather", 4)):
        where = f"{at}.weather[{k}]"
        c.keys(w, {"type", "amount", "color", "wind"}, where)
        if w.get("type") not in WEATHER:
            c.bad(where, f"'type' must be one of {list(WEATHER)}")
        c.num(w, "amount", where, 0, 1)
        c.num(w, "wind", where, -1, 1)
        c.color(w.get("color"), where, "color")

    for k, key in enumerate(c.dicts(s.get("camera"), at + ".camera", 10)):
        where = f"{at}.camera[{k}]"
        c.keys(key, {"at", "x", "y", "zoom", "follow", "shake", "cut"}, where)
        when = key.get("at", 0)
        if isinstance(when, str):
            if word_index(line, when) is None:
                c.bad(where, f"'at' word '{when}' is not in this scene's line")
        else:
            c.num(key, "at", where, 0, 12)
        c.num(key, "x", where, -500, 1600)
        c.num(key, "y", where, 200, 1700)
        c.num(key, "zoom", where, 0.7, 2.2)
        c.num(key, "shake", where, 0, 1)
        if "follow" in key and str(key["follow"]) not in ids:
            c.bad(where, f"'follow' must be an actor or item id of this scene, got {key['follow']!r}")

    if not actors and not items:
        c.bad(at, "has no actors and no items; something must be on screen")
    if len([e for e in events if e.get("do") not in ("keyword", "mood", "face")]) < 1:
        c.bad(at, "nothing happens: add at least one action event tied to a spoken word")
    return words
