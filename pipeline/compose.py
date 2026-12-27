"""storyboard.json + timing.json -> one HyperFrames page. Motion uses the Web Animations API (no GSAP).

Every animation gets a delay and a duration in composition time, so HyperFrames can seek any frame.
"""
from __future__ import annotations

import html
import json
from pathlib import Path

SKY = {"park": ("#8fd3ff", "#e8f7ff", "#79c267"), "room": ("#f6d7a7", "#fbeed7", "#b98257"),
       "city": ("#9db4ff", "#ffe3d1", "#6c7288"), "mountain": ("#7fc4f0", "#f4fbff", "#8aa876"),
       "night": ("#141a3c", "#3b3f75", "#232b45"), "road": ("#ffb36b", "#ffe9c4", "#8b7d6b"),
       "office": ("#cfe3ea", "#eef6f8", "#8794a8")}
FLOOR = 1330


def p(torso=0, head=0, al=22, fl=-10, ar=-22, fr=10, ll=8, sl=0, lr=-8, sr=0, dx=0, dy=0):
    """One pose: joint angles in degrees (0 = hanging down) and a body offset."""
    return (torso, head, al, fl, ar, fr, ll, sl, lr, sr, dx, dy)


ACTIONS = {  # (seconds for one loop, poses)
    "stand": (2.4, [p(), p(torso=2, head=4, al=28, ar=-28, dy=6)]),
    "walk": (1.0, [p(al=-30, ar=30, ll=30, sl=5, lr=-30, sr=30), p(dy=-14),
                   p(al=30, ar=-30, ll=-30, sl=30, lr=30, sr=5), p(dy=-14)]),
    "run": (0.6, [p(torso=14, al=-60, fl=-80, ar=60, fr=-80, ll=50, sl=20, lr=-40, sr=70), p(torso=14, dy=-34),
                  p(torso=14, al=60, fl=-80, ar=-60, fr=-80, ll=-40, sl=70, lr=50, sr=20), p(torso=14, dy=-34)]),
    "sit": (2.6, [p(torso=-4, al=-35, fl=-35, ar=-50, fr=-30, ll=-82, sl=80, lr=-74, sr=76, dy=110),
                  p(torso=2, head=8, al=-40, fl=-40, ar=-55, fr=-35, ll=-82, sl=80, lr=-74, sr=76, dy=114)]),
    "think": (2.2, [p(head=12, ar=-40, fr=-125, al=40, fl=-95), p(torso=3, head=-6, ar=-44, fr=-130, al=40, fl=-95)]),
    "cheer": (0.8, [p(al=112, fl=28, ar=-112, fr=-28), p(al=128, fl=22, ar=-128, fr=-22, dy=-60)]),
    "sad": (3.0, [p(torso=16, head=28, al=4, fl=0, ar=-12, fr=0), p(torso=20, head=34, al=2, ar=-14, dy=8)]),
    "point": (1.8, [p(head=-5, ar=-95, fr=0, al=25), p(torso=4, ar=-112, fr=-4, al=30)]),
    "lift": (1.6, [p(torso=20, al=-55, fl=-30, ar=-75, fr=-20, ll=30, sl=-20, lr=-30, sr=30, dy=40),
                   p(al=130, fl=30, ar=-130, fr=-30)]),
    "sleep": (3.4, [p(torso=-84, head=-6, al=8, fl=0, ar=-8, ll=82, lr=84, dx=60, dy=178),
                    p(torso=-86, head=-8, al=8, fl=0, ar=-8, ll=84, lr=86, dx=60, dy=174)]),
}
JOINTS = ["torso", "head", "al", "fl", "ar", "fr", "ll", "sl", "lr", "sr"]


def limb(a: str, b: str, y: int, l1: int, l2: int, ink: str) -> str:
    line = f'stroke="{ink}" stroke-width="22" stroke-linecap="round"'
    return (f'<g transform="translate(0,{y})"><g data-j="{a}"><line y2="{l1}" {line}/>'
            f'<g transform="translate(0,{l1})"><g data-j="{b}"><line y2="{l2}" {line}/></g></g></g></g>')


def man(emotion: str, ink: str) -> str:
    mouth = {"happy": "M-22 14 Q0 42 22 14", "sad": "M-20 32 Q0 12 20 32", "determined": "M-18 24 L18 20",
             "surprised": "M-10 24 a10 12 0 1 0 20 0 a10 12 0 1 0 -20 0", "neutral": "M-16 22 Q0 28 16 22"}[emotion]
    brow = {"determined": "M-32 -36 L-10 -26 M32 -36 L10 -26", "sad": "M-32 -26 L-10 -36 M32 -26 L10 -36",
            "surprised": "M-32 -40 L-12 -40 M12 -40 L32 -40"}.get(emotion, "M0 0")
    face = "#1b1b2e"
    head = (f'<circle r="68" cy="-4" fill="#fff" stroke="{ink}" stroke-width="16"/>'
            f'<circle cx="-22" cy="-10" r="8" fill="{face}"/><circle cx="22" cy="-10" r="8" fill="{face}"/>'
            f'<path d="{brow}" stroke="{face}" stroke-width="7" fill="none" stroke-linecap="round"/>'
            f'<g class="mouth"><path d="{mouth}" stroke="{face}" stroke-width="8" fill="none" stroke-linecap="round"/></g>')
    torso = (f'<g data-j="torso"><line y2="-190" stroke="{ink}" stroke-width="24" stroke-linecap="round"/>'
             + limb("al", "fl", -170, 105, 100, ink) + limb("ar", "fr", -170, 105, 100, ink)
             + f'<g transform="translate(0,-190)"><g data-j="head"><g transform="translate(0,-70)">{head}</g></g></g></g>')
    return ('<g class="body">' + limb("ll", "sl", 0, 125, 120, ink) + limb("lr", "sr", 0, 125, 120, ink)
            + torso + "</g>")


def scenery(setting: str, ground: str) -> str:
    f = FLOOR
    if setting == "park":
        extra = "".join(f'<rect x="{x}" y="{f-170}" width="30" height="170" fill="#8a5a36"/>'
                        f'<circle cx="{x+15}" cy="{f-230}" r="110" fill="#4f9d55"/>' for x in (70, 940))
    elif setting == "city":
        extra = "".join(f'<rect x="{x}" y="{f-h}" width="150" height="{h}" fill="#5a628a" opacity=".65"/>'
                        for x, h in ((20, 520), (200, 340), (760, 450), (930, 620)))
    elif setting == "mountain":
        extra = f'<path d="M-100 {f} L260 {f-520} L560 {f} Z M380 {f} L800 {f-640} L1200 {f} Z" fill="#6f8bb0"/>'
    elif setting == "night":
        extra = '<circle cx="860" cy="620" r="80" fill="#fff3bf"/>' + "".join(
            f'<circle cx="{(i*173)%1040+20}" cy="{480+(i*97)%480}" r="{3+i%3}" fill="#fff"/>' for i in range(28))
    elif setting == "road":
        extra = f'<circle cx="840" cy="{f-330}" r="120" fill="#fff0b0"/>'
    else:  # room, office
        extra = ('<rect x="90" y="560" width="300" height="300" rx="12" fill="#bfe6ff" stroke="#6b4a32" stroke-width="16"/>'
                 '<line x1="240" y1="560" x2="240" y2="860" stroke="#6b4a32" stroke-width="12"/>')
        if setting == "office":
            extra += ('<rect x="760" y="600" width="240" height="180" rx="10" fill="#fff" stroke="#5b4636" stroke-width="12"/>'
                      '<path d="M790 740 L840 700 L890 720 L965 640" fill="none" stroke="#3a86ff" stroke-width="14"/>')
    base = f'<rect x="-60" y="{f}" width="1200" height="{1980 - f}" fill="{ground}"/>'
    if setting == "road":
        base += f'<path d="M430 {f} L190 1980 L890 1980 L650 {f} Z" fill="#555"/>'
    return extra + base


def prop(name: str) -> str:
    """Drawn around (0,0) = standing on the floor."""
    s = 'stroke="#1b1b2e" stroke-width="9" stroke-linejoin="round"'
    return {
        "tree": f'<rect x="-22" y="-210" width="44" height="210" fill="#8a5a36" {s}/><circle cy="-280" r="120" fill="#56ab5c" {s}/>',
        "book": f'<path d="M-100 -130 Q-50 -165 0 -130 Q50 -165 100 -130 L100 -10 Q50 -45 0 -10 Q-50 -45 -100 -10 Z" fill="#fff" {s}/><line y1="-130" y2="-10" {s}/>',
        "clock": f'<circle cy="-130" r="120" fill="#fff" {s}/><line y1="-130" y2="-215" {s}/><line y1="-130" x2="65" y2="-130" {s}/>',
        "rock": f'<path d="M-140 0 L-100 -110 L-10 -160 L100 -120 L140 0 Z" fill="#9b9ba8" {s}/>',
        "plant": f'<path d="M0 -90 V-220 M0 -160 Q-80 -170 -90 -240 Q-10 -230 0 -160 M0 -190 Q80 -200 90 -270 Q10 -260 0 -190" fill="#62b85f" {s}/><path d="M-70 -90 L70 -90 L50 0 L-50 0 Z" fill="#c4673f" {s}/>',
        "trophy": f'<path d="M-80 -230 H80 Q80 -100 0 -90 Q-80 -100 -80 -230 Z M-20 -90 H20 V-30 H60 V0 H-60 V-30 H-20 Z" fill="#ffc933" {s}/>',
        "phone": f'<rect x="-65" y="-230" width="130" height="230" rx="22" fill="#2b2f42" {s}/><rect x="-48" y="-205" width="96" height="170" fill="#8fe3ff"/>',
        "bulb": f'<rect x="-38" y="-105" width="76" height="105" fill="#aaa" {s}/><circle cy="-190" r="90" fill="#ffe45c" {s}/>',
        "ladder": '<path d="M-70 0 L-30 -460 M70 0 L110 -460 M-62 -90 H78 M-54 -180 H86 M-46 -270 H94 M-38 -360 H102" fill="none" stroke="#8a5a36" stroke-width="20" stroke-linecap="round"/>',
    }.get(name, "")


def chunks(words: list, size: int = 3) -> list:
    out, group = [], []
    for w in words:
        group.append(w)
        if len(group) == size or w["w"][-1] in ".,!?;:":
            out.append(group)
            group = []
    return out + ([group] if group else [])


def compose(data_dir: Path, target: Path) -> float:
    board = json.loads((data_dir / "storyboard.json").read_text(encoding="utf-8"))["scenes"]
    timing = json.loads((data_dir / "timing.json").read_text(encoding="utf-8"))
    title = json.loads((data_dir / "script.json").read_text(encoding="utf-8"))["title"]
    total = timing["duration"]
    scenes, anims = [], []  # anims: [selector, keyframes, delay_ms, duration_ms, iterations, fill]

    def add(sel, frames, start, length, count=1, fill="both"):
        anims.append([sel, frames, round(start * 1000, 1), round(max(length, 0.05) * 1000, 1), count, fill])

    for i, (shot, t) in enumerate(zip(board, timing["scenes"])):
        start, dur, sid = t["start"], t["duration"], f"#s{i}"
        top, bottom, ground = SKY[shot["setting"]]
        ink = "#f4f4ff" if shot["setting"] == "night" else "#1b1b2e"
        flip = -1 if i % 2 else 1
        man_x, prop_x = 540 - 180 * flip, 540 + 260 * flip
        words, key = t["words"], shot["keyword"]
        key_words = [k.strip(".,!?").lower() for k in key.split()]
        key_at = next((w["s"] for w in words if w["w"].lower().strip(".,!?") in key_words), 0.4)
        caps, groups = [], chunks(words)
        for c, group in enumerate(groups):
            begin = start + (group[0]["s"] if c else 0)
            end = start + (groups[c + 1][0]["s"] if c + 1 < len(groups) else dur)
            spans = []
            for k, w in enumerate(group):
                wid = f"w{i}_{c}_{k}"
                spans.append(f'<span id="{wid}">{html.escape(w["w"])}</span>')
                add(f"#{wid}", [{"color": "#ffd23f"}, {"color": "#ffd23f"}], start + w["s"], w["e"] - w["s"], fill="none")
            caps.append(f'<div class="cap" id="c{i}_{c}"><p>{" ".join(spans)}</p></div>')
            add(f"#c{i}_{c}", [{"opacity": 1}, {"opacity": 1}], begin, end - begin, fill="none")
        for w in words:  # the mouth opens while a word is spoken
            add(f"{sid} .mouth", [{"transform": "scaleY(1)"}, {"transform": "scaleY(2.2)"}, {"transform": "scaleY(1)"}],
                start + w["s"], w["e"] - w["s"], fill="none")
        length, poses = ACTIONS[shot["action"]]
        loop = poses + [poses[0]]
        for j, joint in enumerate(JOINTS):
            add(f'{sid} [data-j="{joint}"]', [{"transform": f"rotate({q[j]}deg)"} for q in loop],
                start, length, dur / length)
        add(f"{sid} .body", [{"transform": f"translate({q[10]}px,{q[11]}px)"} for q in loop], start, length, dur / length)
        size = 1.3
        travel = 130 if shot["action"] in ("walk", "run") else 0
        add(f"{sid} .actor", [{"transform": f"translate({man_x - travel * flip}px,{FLOOR - 245 * size}px) scale({size})"},
                              {"transform": f"translate({man_x + travel * flip}px,{FLOOR - 245 * size}px) scale({size})"}], start, dur)
        add(f"{sid} .camera", [{"transform": "scale(1)"}, {"transform": "scale(1.07)"}], start, dur)
        add(f"{sid} .prop", [{"transform": "scale(0)"}, {"transform": "scale(1.15)", "offset": 0.7},
                             {"transform": "scale(1)"}], start + 0.15, 0.55)
        add(f"{sid} .key", [{"opacity": 0, "transform": "scale(.4)"}, {"opacity": 1, "transform": "scale(1.1)", "offset": .7},
                            {"opacity": 1, "transform": "scale(1)"}], start + key_at, 0.45)
        stool = '<path d="M-95 118 H25 M-80 118 L-90 245 M10 118 L20 245" stroke="#8a5a36" stroke-width="24" stroke-linecap="round"/>'
        scenes.append(
            f'<section class="clip" id="s{i}" data-start="{start:.4f}" data-duration="{dur:.4f}" data-track-index="0" '
            f'style="background:linear-gradient({top},{bottom})"><svg viewBox="0 0 1080 1920" width="1080" height="1920">'
            f'<g class="camera">{scenery(shot["setting"], ground)}<g transform="translate({prop_x},{FLOOR})">'
            f'<g class="prop">{prop(shot["prop"])}</g></g><g class="actor">{stool if shot["action"] == "sit" else ""}{man(shot["emotion"], ink)}</g></g></svg>'
            f'<div class="key">{html.escape(key.upper())}</div>{"".join(caps)}</section>')

    page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><style>
*{{margin:0;padding:0;box-sizing:border-box}} body{{width:1080px;height:1920px;overflow:hidden;font-family:'Noto Sans','DejaVu Sans',sans-serif;font-weight:800}}
#root{{position:relative;width:1080px;height:1920px;overflow:hidden}} section{{position:absolute;inset:0;overflow:hidden}} svg{{position:absolute;left:0;top:0}}
.camera{{transform-origin:540px 1100px}} .mouth{{transform-origin:0 20px}}
.title{{position:absolute;top:150px;width:100%;padding:0 60px;text-align:center;font-size:60px;color:#fff;-webkit-text-stroke:12px #1b1b2e;paint-order:stroke fill}}
.key{{position:absolute;top:340px;width:100%;text-align:center;font-size:104px;color:#ff5a5f;-webkit-text-stroke:16px #fff;paint-order:stroke fill;opacity:0}}
.cap{{position:absolute;top:1470px;width:100%;padding:0 80px;text-align:center;opacity:0}}
.cap p{{font-size:80px;line-height:1.25;color:#fff;-webkit-text-stroke:14px #1b1b2e;paint-order:stroke fill}}
</style></head><body>
<div id="root" data-no-timeline data-composition-id="main" data-start="0" data-duration="{total:.4f}" data-width="1080" data-height="1920">
{"".join(scenes)}
<div class="clip title" id="title" data-start="0" data-duration="{total:.4f}" data-track-index="1">{html.escape(title)}</div>
</div>
<script>
for (const [sel, frames, delay, duration, iterations, fill] of {json.dumps(anims).replace("</", "<\\/")}) {{
  document.querySelector(sel).animate(frames, {{delay, duration, iterations, fill, easing: "linear"}}).pause();
}}
</script></body></html>
"""
    target.write_text(page, encoding="utf-8")
    return total
