"""One scene being acted out: actors, items and camera, stepped frame by frame. No drawing here.

The same JSON and timing always give the same frames: there is no unseeded randomness.
"""
from __future__ import annotations

import math

from .scene import GROUND, path_commands, word_index

FPS = 30
HIP, TORSO, THIGH, SHIN, UPPER, FORE, HEAD_R = 240, 190, 125, 120, 105, 100, 68
SPEED = {"walk": 260, "run": 540, "sneak": 150, "swim": 240, "climb": 220, "fly": 420}
HANDLING_QUEUE = ("pick_up", "put_down", "throw", "push", "pull")


def ease(u: float) -> float:
    u = min(1.0, max(0.0, u))
    return u * u * (3 - 2 * u)


def lerp(a, b, u):
    return a + (b - a) * u


# ---------------------------------------------------------------- poses
# A pose: hip height above the feet, body lean and head tilt (degrees, + = forward), whole-body roll,
# hands relative to the shoulder and feet relative to the hip. +x is the way the actor faces.
def pose(hip=HIP, lean=3, head=0, roll=0, hl=(-18, 196), hr=(22, 194), fl=None, fr=None):
    return {"hip": hip, "lean": lean, "head": head, "roll": roll, "hl": list(hl), "hr": list(hr),
            "fl": list(fl or (-36, hip)), "fr": list(fr or (36, hip))}


STANCES = {
    "stand": pose(),
    "sit": pose(hip=125, lean=-4, hl=(65, 165), hr=(90, 155), fl=(125, 125), fr=(160, 125)),
    "kneel": pose(hip=125, lean=8, hl=(20, 190), hr=(60, 170), fl=(-125, 122), fr=(80, 125)),
    "crouch": pose(hip=135, lean=38, head=-10, hl=(60, 170), hr=(95, 150), fl=(-30, 135), fr=(55, 135)),
    "lie": pose(hip=28, lean=0, roll=-90, hl=(-30, 195), hr=(20, 195), fl=(-14, 242), fr=(16, 242)),
    "fallen_forward": pose(hip=28, lean=0, roll=90, hl=(60, -120), hr=(90, -90), fl=(-14, 242), fr=(16, 242)),
}


def mix(a: dict, b: dict, u: float) -> dict:
    return {k: [lerp(x, y, u) for x, y in zip(a[k], b[k])] if isinstance(a[k], list) else lerp(a[k], b[k], u)
            for k in a}


def walk_pose(phase: float, kind: str) -> dict:
    stride, lift, lean, swing, hip = {"walk": (58, 46, 7, 55, 232), "run": (105, 95, 18, 110, 222),
                                      "sneak": (60, 70, 30, 30, 180)}[kind]

    def foot(q):
        q %= 1.0
        if q < 0.5:
            return (stride * (1 - 4 * q), hip)
        u = (q - 0.5) * 2
        return (stride * (2 * u - 1), hip - lift * math.sin(math.pi * u))

    s = math.cos(2 * math.pi * phase)
    bob = abs(math.sin(2 * math.pi * phase)) * (22 if kind == "run" else 9)
    arm_y = 110 if kind == "run" else 188
    return pose(hip=hip + bob, lean=lean, hl=(swing * s, arm_y), hr=(-swing * s, arm_y),
                fl=foot(phase), fr=foot(phase + 0.5))


# ---------------------------------------------------------------- object size
def part_bounds(parts: list) -> tuple:
    """Rough (left, top, right, bottom) of a list of shapes, used to know where to grab or push."""
    xs, ys = [], []
    for s in parts or []:
        kind, pts = s["type"], []
        if kind == "rect":
            pts = [(s["x"], s["y"]), (s["x"] + s["w"], s["y"] + s["h"])]
        elif kind == "circle":
            pts = [(s["x"] - s["r"], s["y"] - s["r"]), (s["x"] + s["r"], s["y"] + s["r"])]
        elif kind == "ellipse":
            pts = [(s["x"] - s["w"] / 2, s["y"] - s["h"] / 2), (s["x"] + s["w"] / 2, s["y"] + s["h"] / 2)]
        elif kind == "line":
            pts = [(s["x1"], s["y1"]), (s["x2"], s["y2"])]
        elif kind == "poly":
            pts = s["points"]
        elif kind == "path":
            pts = [(n[i], n[i + 1]) for _, n in path_commands(s["d"]) for i in range(0, len(n), 2)]
        elif kind == "text":
            half = len(s.get("text", "")) * s["size"] * 0.3
            pts = [(s["x"] - half, s["y"] - s["size"]), (s["x"] + half, s["y"])]
        elif kind == "group":
            a, b, c, d = part_bounds(s.get("parts"))
            ox, oy = s.get("x", 0), s.get("y", 0)
            pts = [(a + ox, b + oy), (c + ox, d + oy)]
        rep = s.get("repeat") or {"count": 1}
        for k in (0, rep["count"] - 1):
            for x, y in pts:
                xs.append(x + k * rep.get("dx", 0))
                ys.append(y + k * rep.get("dy", 0))
    return (min(xs), min(ys), max(xs), max(ys)) if xs else (-40, -80, 40, 0)


class Item:
    def __init__(self, spec: dict, objects: dict, floor: float):
        obj = objects.get(spec.get("use"), {})
        self.parts = obj.get("parts") or spec.get("parts") or []
        self.id = spec.get("id", "")
        self.scale = spec.get("scale", 1.0)
        self.flip = -1 if spec.get("flip") else 1
        self.rot = spec.get("rot", 0.0)
        self.x = spec["x"]
        y = spec.get("y", "ground")
        self.y = floor if y == "ground" else y
        self.depth = spec.get("depth", 1.0)
        self.front = bool(spec.get("front"))
        self.visible = not spec.get("hidden")
        left, top, right, bottom = part_bounds(self.parts)
        grip = obj.get("grip") or [(left + right) / 2, (top + bottom) / 2]
        self.box = (left, top, right, bottom)
        self.grip_local = grip
        self.holder = None
        self.motion = None
        self.spin = 0.0
        self.broken = None  # seconds since it broke

    @property
    def half_width(self) -> float:
        return max(20.0, (self.box[2] - self.box[0]) / 2 * self.scale)

    @property
    def height(self) -> float:
        return max(20.0, (self.box[3] - self.box[1]) * self.scale)

    def grip(self) -> tuple:
        return (self.x + self.grip_local[0] * self.scale * self.flip, self.y + self.grip_local[1] * self.scale)

    def hold_at(self, hx: float, hy: float) -> None:
        self.x = hx - self.grip_local[0] * self.scale * self.flip
        self.y = hy - self.grip_local[1] * self.scale

    def rest_y(self, floor: float) -> float:
        return floor - self.box[3] * self.scale

    def step(self, dt: float) -> None:
        self.rot += self.spin * dt
        if self.broken is not None:
            self.broken += dt
        if self.motion and self.motion(dt):
            self.motion = None


def fall_motion(item: Item, floor: float, gravity: float):
    state = {"v": 0.0, "bounces": 0}

    def step(dt):
        state["v"] += 2600 * gravity * dt
        item.y += state["v"] * dt
        rest = item.rest_y(floor)
        if item.y >= rest:
            item.y = rest
            state["bounces"] += 1
            state["v"] *= -0.32
            return state["bounces"] > 2 or abs(state["v"]) < 90
        return False

    return step


def arc_motion(item: Item, to: tuple, dur: float, arc: float, spin: float = 0.0, then=None):
    start, state = (item.x, item.y), {"t": 0.0}

    def step(dt):
        state["t"] += dt
        u = min(1.0, state["t"] / dur)
        item.x = lerp(start[0], to[0], u)
        item.y = lerp(start[1], to[1], u) - arc * 4 * u * (1 - u)
        item.rot += spin * dt
        if u >= 1 and then:
            then()
            return False
        return u >= 1

    return step


class Actor:
    def __init__(self, spec: dict, look: dict, floor: float, items: dict):
        self.id, self.look = spec["id"], look
        self.scale = look.get("scale", 1.0)
        self.x = spec["x"]
        y = spec.get("y", "ground")
        self.y = floor if y == "ground" else y
        self.face = -1 if spec.get("face") == "left" else 1
        self.mood = spec.get("mood", "neutral")
        self.stance = spec.get("pose", "stand")
        self.holding = items.get(spec.get("holds"))
        if self.holding:
            self.holding.holder = self
        self.visible = not spec.get("hidden")
        self.pose = dict(self.rest_pose(0.0))
        self.action = None
        self.queue: list = []
        self.bubble = None  # (text, kind, seconds left)
        self.talk = 0.0

    def rest_pose(self, t: float) -> dict:
        p = {k: list(v) if isinstance(v, list) else v for k, v in STANCES[self.stance].items()}
        breath = math.sin(t * 2.2 + self.x * 0.01)
        p["lean"] += breath * 1.2
        p["head"] += breath * 2
        if self.holding and self.stance in ("stand", "sit", "kneel"):
            p["hl"], p["hr"] = [88, 92], [100, 80]
        return p

    # ---- geometry in world space
    def shoulder(self, p=None) -> tuple:
        p = p or self.pose
        a = math.radians(p["lean"])
        lx, ly = math.sin(a) * (TORSO - 20), -math.cos(a) * (TORSO - 20)
        r = math.radians(p["roll"])
        rx, ry = lx * math.cos(r) - ly * math.sin(r), lx * math.sin(r) + ly * math.cos(r)
        return (self.x + rx * self.face * self.scale, self.y + (ry - p["hip"]) * self.scale)

    def local_hand(self, wx: float, wy: float, p: dict) -> list:
        """World point -> hand target relative to the shoulder (limited to the arm's length)."""
        sx, sy = self.shoulder(p)
        dx, dy = (wx - sx) * self.face / self.scale, (wy - sy) / self.scale
        d = math.hypot(dx, dy)
        reach = UPPER + FORE - 2
        return [dx * reach / d, dy * reach / d] if d > reach else [dx, dy]

    def hand_world(self) -> tuple:
        sx, sy = self.shoulder()
        hx = (self.pose["hl"][0] + self.pose["hr"][0]) / 2
        hy = (self.pose["hl"][1] + self.pose["hr"][1]) / 2
        return (sx + hx * self.face * self.scale, sy + hy * self.scale)


class Stage:
    def __init__(self, spec: dict, data: dict, words: list, duration: float):
        self.spec, self.duration, self.t = spec, duration, 0.0
        ground = spec.get("ground", {"color": "#5b8c5a"})
        self.floor = (ground or {}).get("y", GROUND)
        self.gravity = spec.get("gravity", 1.0)
        objects = data.get("objects") or {}
        self.backdrop = [Item(t, objects, self.floor) for t in spec.get("backdrop") or []]
        self.items = {t["id"]: Item(t, objects, self.floor) for t in spec.get("items") or []}
        cast = data.get("cast") or {}
        self.actors = {t["id"]: Actor(t, cast.get(t["id"], {}), self.floor, self.items)
                       for t in spec.get("actors") or []}
        self.effects: list = []  # dicts with "kind" and "age"
        line = spec.get("line", "")

        def when(at) -> float:
            if isinstance(at, str):
                i = word_index(line, at)
                return words[i]["s"] if i is not None and i < len(words) else 0.0
            return min(float(at), max(0.0, duration - 0.2))

        self.events = sorted(((when(e.get("at", 0)), k, e) for k, e in enumerate(spec.get("events") or [])),
                             key=lambda x: x[:2])
        self.keys = sorted(((when(c.get("at", 0)), k, c) for k, c in enumerate(spec.get("camera") or [])),
                           key=lambda x: x[:2])
        for a in self.actors.values():  # words spoken move the mouth of whoever is on screen first
            a.talk = 0.0
        self.words = words
        self.camera = None

    # ------------------------------------------------------------ actions
    def start_event(self, e: dict) -> None:
        do = e["do"]
        if "who" in e:
            actor = self.actors[e["who"]]
            if do == "face":
                actor.face = -1 if e["value"] == "left" else 1
            elif do == "mood":
                actor.mood = e["value"]
            elif do in ("say", "emote"):
                actor.bubble = [e["text"], do, e.get("dur", 1.8), 0.0]
            elif do in ("show", "hide"):
                actor.visible = do == "show"
            elif do == "fall":  # a fall interrupts anything and drops what was carried
                actor.queue.clear()
                if actor.holding:
                    held, actor.holding = actor.holding, None
                    held.holder, held.motion = None, fall_motion(held, self.floor, self.gravity)
                self.begin(actor, e)
            elif actor.action and (actor.action["do"] in HANDLING_QUEUE
                                   or (actor.action["do"] in (*SPEED, "jump") and do not in (*SPEED, "jump"))):
                actor.queue.append(e)  # arrive / finish carrying before the next thing
            else:
                self.begin(actor, e)
        elif "item" in e:
            self.item_event(self.items[e["item"]], e)
        else:
            self.effects.append({"kind": do, "age": 0.0, "dur": e.get("dur", 1.4 if do == "keyword" else 0.6),
                                 "text": e.get("text", ""), "color": e.get("color"),
                                 "x": e.get("x", 540), "y": e.get("y", 900)})

    def item_event(self, item: Item, e: dict) -> None:
        do, dur = e["do"], e.get("dur", 1.0)
        if do == "move":
            item.holder = None
            item.motion = arc_motion(item, tuple(e["to"]), dur, e.get("arc", 0))
        elif do == "fall":
            item.holder = None
            item.motion = fall_motion(item, self.floor, self.gravity)
        elif do == "spin":
            item.spin = e.get("value", 180)
        elif do in ("rotate", "grow"):
            attr = "rot" if do == "rotate" else "scale"
            start, end, state = getattr(item, attr), max(0.05, e["value"]) if attr == "scale" else e["value"], {"t": 0}

            def step(dt):
                state["t"] += dt
                setattr(item, attr, lerp(start, end, ease(state["t"] / dur)))
                return state["t"] >= dur
            item.motion = step
        elif do in ("shake", "float"):
            base, state = (item.x, item.y), {"t": 0}
            length = e.get("dur", 1.0 if do == "shake" else 8.0)

            def step(dt):
                state["t"] += dt
                if do == "shake":
                    item.x = base[0] + (14 * math.sin(state["t"] * 55) if state["t"] < length else 0)
                else:
                    item.y = base[1] - 26 * state["t"] + 14 * math.sin(state["t"] * 3)
                    item.x = base[0] + 18 * math.sin(state["t"] * 1.7)
                return state["t"] >= length
            item.motion = step
        elif do == "break":
            item.broken = 0.0
        else:
            item.visible = do == "show"

    def begin(self, a: Actor, e: dict) -> None:
        do = e["do"]
        item = self.items.get(e.get("item"))
        x0, y0 = a.x, a.y
        approach, target_x = 0.0, a.x
        to = e.get("to")
        tx, ty = (to + [a.y])[:2] if isinstance(to, list) else (to, a.y)
        if do in ("pick_up", "push", "pull") and item:
            if do == "pick_up":
                side = 1 if a.x <= item.x else -1
                target_x = item.x - side * (item.half_width * 0.5 + 75 * a.scale)
            else:
                direction = 1 if tx >= item.x else -1
                side = direction if do == "push" else -direction
                target_x = item.x - side * (item.half_width + 105 * a.scale)
            approach = min(1.6, abs(target_x - a.x) / 330)
        elif do == "put_down" and tx is not None:
            target_x = tx
            approach = min(1.6, abs(target_x - a.x) / 300)
        if do in SPEED:
            dur = max(0.4, math.hypot(tx - x0, ty - y0) / SPEED[do])
        elif do in ("push", "pull"):
            dur = max(0.8, abs(tx - item.x) / 210)
        else:
            dur = {"jump": 0.9, "fall": 0.75, "get_up": 1.0, "pick_up": 1.0, "put_down": 0.8, "throw": 1.0,
                   "kick": 0.7, "punch": 0.5, "wave": 1.5, "cheer": 1.5, "nod": 1.0, "shrug": 1.2}.get(
                       do, 0.5 if do in ("stand", "sit", "kneel", "crouch", "lie") else 1.6)
        dur = e.get("dur", dur)
        a.action = {"do": do, "t": 0.0, "dur": dur, "approach": approach, "x0": x0, "y0": y0, "tx": tx, "ty": ty,
                    "target_x": target_x, "item": item, "e": e, "done": False,
                    "item_x0": item.x if item else 0,
                    "from": a.stance}
        if do == "drop" and a.holding:
            held, a.holding = a.holding, None
            held.holder = None
            held.motion = fall_motion(held, self.floor, self.gravity)
        if do == "stand" or do in SPEED or do in ("jump", "pick_up", "push", "pull", "throw"):
            a.stance = "stand"
        if do in SPEED or do == "jump":
            if abs(tx - x0) > 2:
                a.face = 1 if tx > x0 else -1

    def act(self, a: Actor, dt: float) -> dict:
        """Target pose for this frame; also moves the actor and whatever is being handled."""
        act = a.action
        if not act:
            return a.rest_pose(self.t)
        act["t"] += dt
        do, item, t = act["do"], act["item"], act["t"]
        if act["approach"] > 0 and t <= act["approach"]:
            u = t / act["approach"]
            a.x = lerp(act["x0"], act["target_x"], u)
            if abs(act["target_x"] - act["x0"]) > 2:
                a.face = 1 if act["target_x"] > act["x0"] else -1
            p = walk_pose(u * abs(act["target_x"] - act["x0"]) / (230 * a.scale), "walk")
            if a.holding:
                p["hl"], p["hr"] = [88, 92], [100, 80]
            return p
        t -= act["approach"]
        u = min(1.0, t / act["dur"])
        p = a.rest_pose(self.t)

        if do in SPEED:
            a.x, a.y = lerp(act["x0"], act["tx"], u), lerp(act["y0"], act["ty"], u)
            dist = math.hypot(act["tx"] - act["x0"], act["ty"] - act["y0"]) * u
            if do in ("walk", "run", "sneak"):
                p = walk_pose(dist / ((230 if do != "run" else 420) * a.scale), do)
            elif do == "climb":
                s = math.sin(dist / 35)
                p = pose(hip=190, lean=6, hl=(55, -110 - 55 * s), hr=(65, -110 + 55 * s),
                         fl=(20, 160 + 55 * s), fr=(35, 160 - 55 * s))
            elif do == "swim":
                s = self.t * 7
                p = pose(hip=170, lean=0, head=-45, roll=72, hl=(110 * math.cos(s), 110 * math.sin(s)),
                         hr=(-110 * math.cos(s), -110 * math.sin(s)),
                         fl=(30 * math.sin(s * 1.5), 236), fr=(-30 * math.sin(s * 1.5), 236))
            else:  # fly
                p = pose(hip=230, lean=0, head=-35, roll=60, hl=(30, -200), hr=(70, -185), fl=(-25, 235), fr=(5, 235))
            if a.holding:
                p["hl"], p["hr"] = [88, 92], [100, 80]
        elif do == "jump":
            v = min(1.0, max(0.0, (u - 0.18) / 0.68))
            height = act["e"].get("height", 230 / max(0.3, self.gravity))
            a.x = lerp(act["x0"], act["tx"], v)
            a.y = lerp(act["y0"], act["ty"], v) - height * 4 * v * (1 - v)
            if u < 0.18 or u > 0.86:
                p = STANCES["crouch"]
            else:
                p = pose(hip=185, lean=12, hl=(80, -120), hr=(110, -90), fl=(-45, 150), fr=(75, 165))
        elif do in ("stand", "sit", "kneel", "crouch", "lie"):
            if u >= 1:
                a.stance = do
            p = mix(STANCES[act["from"]], STANCES[do], ease(u))
        elif do == "fall":
            end = "fallen_forward" if act["e"].get("value") == "forward" else "lie"
            v = u * u  # gravity: slow at first, fast at the end
            p = mix(STANCES[act["from"]], STANCES[end], v)
            if u < 0.8:
                p["hl"], p["hr"] = [-120, -110], [130, -100]
            a.stance = end
        elif do == "get_up":
            low = STANCES[act["from"]]
            p = mix(low, STANCES["crouch"], ease(u * 2)) if u < 0.5 else mix(
                STANCES["crouch"], STANCES["stand"], ease(u * 2 - 1))
            if u >= 1:
                a.stance = "stand"
        elif do == "wave":
            p["hr"] = [75 + 45 * math.sin(t * 13), -130]
        elif do == "raise":
            p["hl"], p["hr"] = [30, -190], [75, -180]
            p["head"] = -14
        elif do == "cheer":
            hop = abs(math.sin(t * 7))
            p["hl"], p["hr"] = [-95, -150], [105, -150]
            p["hip"] += 45 * hop
            p["fl"][1] = p["fr"][1] = HIP - 20 * hop
        elif do == "sad":
            p = pose(hip=232, lean=16, head=32, hl=(6, 202), hr=(14, 200))
        elif do == "think":
            p["head"] = 12 + 4 * math.sin(t * 3)
            p["hr"], p["hl"] = [32, -28], [55, 115]
        elif do == "nod":
            p["head"] = 22 * abs(math.sin(t * 8))
        elif do == "shrug":
            p["hl"], p["hr"] = [-125, 55], [125, 55]
            p["head"] = -12
        elif do == "dance":
            s = math.sin(t * 9)
            p = pose(hip=218 + 22 * abs(s), lean=10 * s, head=8 * s, hl=(-100, -40 - 110 * s), hr=(100, -40 + 110 * s),
                     fl=(-55, 218 - 45 * max(0, s)), fr=(55, 218 - 45 * max(0, -s)))
        elif do in ("point", "look", "reach"):
            aim = item.grip() if item else act["e"]["to"]
            if abs(aim[0] - a.x) > 5:
                a.face = 1 if aim[0] > a.x else -1
            sx, sy = a.shoulder(p)
            angle = math.atan2(aim[1] - sy, (aim[0] - sx) * a.face)
            if do == "look":
                p["head"] = max(-35, min(35, math.degrees(angle)))
            else:
                p["hr"] = [200 * math.cos(angle), 200 * math.sin(angle)]
                if do == "reach":
                    p["hl"] = [188 * math.cos(angle), 188 * math.sin(angle) + 20]
        elif do == "kick":
            v = math.sin(math.pi * u)
            p["fr"] = [36 + 165 * v, HIP - 150 * v]
            p["lean"] = -14 * v
        elif do == "punch":
            v = math.sin(math.pi * u)
            p["hr"] = [30 + 172 * v, 190 * (1 - v)]
            p["lean"] = 14 * v
        elif do == "pick_up" and item:
            a.face = 1 if item.x >= a.x else -1
            if u < 0.55 and item.holder is not a:
                p = mix(STANCES["stand"], STANCES["crouch"], ease(u / 0.45))
                p["hl"] = p["hr"] = a.local_hand(*item.grip(), p)
            else:
                if item.holder is not a:
                    a.holding, item.holder, item.motion = item, a, None
                p = mix(STANCES["crouch"], a.rest_pose(self.t), ease((u - 0.55) / 0.45))
        elif do == "put_down" and a.holding:
            if u < 0.6:
                p = mix(a.rest_pose(self.t), STANCES["crouch"], ease(u / 0.6))
            else:
                held, a.holding = a.holding, None
                held.holder = None
                held.x, held.y = a.x + a.face * (held.half_width * 0.6 + 80 * a.scale), held.rest_y(a.y)
                p = STANCES["crouch"]
        elif do == "put_down":
            p = mix(STANCES["crouch"], STANCES["stand"], ease((u - 0.6) / 0.4))
        elif do == "throw":
            tx, ty = act["e"]["to"]
            if not act["done"]:
                a.face = 1 if tx >= a.x else -1
            if u < 0.4:
                p["hl"] = p["hr"] = [-95, -115]
                p["lean"] = -16
            else:
                p["hl"] = p["hr"] = [150, -75]
                p["lean"] = 20
                if a.holding and not act["done"]:
                    held, a.holding = a.holding, None
                    held.holder, act["done"] = None, True
                    dist = math.hypot(tx - held.x, ty - held.y)
                    flight = max(0.4, min(1.6, dist / 900 / max(0.35, self.gravity) ** 0.5))
                    land = fall_motion(held, self.floor, self.gravity)

                    def settle(held=held, land=land):
                        if held.y < held.rest_y(self.floor) - 8 and ty >= self.floor - 60:
                            held.motion = land

                    held.motion = arc_motion(held, (tx, ty), flight, 130 + dist * 0.18, 300 * a.face, settle)
        elif do in ("push", "pull") and item:
            direction = 1 if act["tx"] >= act["item_x0"] else -1
            a.face = direction if do == "push" else -direction
            item.holder = None
            moved = (act["tx"] - act["item_x0"]) * u
            item.x = act["item_x0"] + moved
            a.x = act["target_x"] + moved
            p = walk_pose(abs(moved) / (200 * a.scale), "walk")
            p["lean"], p["hip"] = (26, 215) if do == "push" else (-16, 215)
            p["fl"][1] = min(p["fl"][1], 215)
            p["fr"][1] = min(p["fr"][1], 215)
            edge = item.x - a.face * item.half_width
            height = item.y + item.box[3] * item.scale - min(item.height * 0.7, 300 * a.scale)
            p["hl"] = p["hr"] = a.local_hand(edge, height, p)

        if u >= 1:
            a.action = None
            if a.queue:
                self.begin(a, a.queue.pop(0))
        return p

    # ------------------------------------------------------------ frame
    def step(self) -> None:
        """Advance to the next frame (call once before drawing each frame)."""
        dt = 1 / FPS
        while self.events and self.events[0][0] <= self.t + 1e-6:
            self.start_event(self.events.pop(0)[2])
        for item in [*self.items.values(), *self.backdrop]:
            item.step(dt)
        for a in self.actors.values():
            target = self.act(a, dt)
            quick = a.action and a.action["do"] in ("walk", "run", "sneak", "swim", "climb", "wave", "dance", "kick",
                                                    "punch", "fall", "throw")
            a.pose = mix(a.pose, target, 0.75 if quick else 0.33)
            if a.holding:
                a.holding.hold_at(*a.hand_world())
                a.holding.rot *= 0.7
            if a.bubble:
                a.bubble[2] -= dt
                a.bubble[3] += dt
                if a.bubble[2] <= 0:
                    a.bubble = None
        for fx in self.effects:
            fx["age"] += dt
        self.effects = [f for f in self.effects if f["age"] < f["dur"]]
        self.move_camera()
        self.t += dt

    def move_camera(self) -> None:
        key = {}
        for at, _, k in self.keys:
            if at > self.t + 1e-6:
                break
            key = k
        x, y = key.get("x", 540), key.get("y", 960)
        zoom = key.get("zoom", 1.0 + 0.05 * min(1.0, self.t / max(1.0, self.duration)))
        target = self.actors.get(key.get("follow")) or self.items.get(key.get("follow"))
        if target:
            x = target.x
            y = key.get("y", min(1100, target.y - 260))
            zoom = key.get("zoom", 1.25)
        want = [x, y, zoom]
        if self.camera is None or (key.get("cut") and key is not getattr(self, "last_key", None)):
            self.camera = want
        else:
            self.camera = [lerp(c, w, 0.11) for c, w in zip(self.camera, want)]
        self.last_key = key
        self.shake = key.get("shake", 0)
