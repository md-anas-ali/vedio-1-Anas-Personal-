"""Jointed stickman: every action returns joint targets; two-bone IK fills elbows and knees."""
from __future__ import annotations

import math

from .draw import ltrb, OUTLINE, fill, limb, lerp, smooth, stroke, rgb

THIGH, SHIN, TORSO, UPPER, FORE, HEAD = 72.0, 72.0, 104.0, 60.0, 58.0, 36.0


def _ik(root, target, a, b, bend):
    dx, dy = target[0] - root[0], target[1] - root[1]
    d = max(1e-3, math.hypot(dx, dy))
    reach = min(d, a + b - 0.01)
    ux, uy = dx / d, dy / d
    end = (root[0] + ux * reach, root[1] + uy * reach)
    along = (a * a - b * b + reach * reach) / (2 * reach)
    off = math.sqrt(max(0.0, a * a - along * along)) * bend
    joint = (root[0] + ux * along - uy * off, root[1] + uy * along + ux * off)
    return joint, end


def pose(action: str, t: float) -> dict:
    """Pose in local space: origin at feet, +x is the facing direction, -y is up."""
    s, c = math.sin, math.cos
    breathe = s(t * 2.2) * 2.5
    p = dict(hip=(0, -138 + breathe), lean=0.05, hl=(-18, -128), hr=(26, -128),
             fl=(-28, 0), fr=(30, 0), head=0.0)
    if action in ("walk", "run", "push", "pull", "carry"):
        rate = {"walk": 5.6, "run": 10.5, "push": 4.2, "pull": 4.0, "carry": 4.6}[action]
        stride = {"walk": 46, "run": 72, "push": 40, "pull": 36, "carry": 34}[action]
        lift = {"walk": 22, "run": 52, "push": 16, "pull": 14, "carry": 16}[action]
        w = t * rate
        for key, ph in (("fl", 0.0), ("fr", math.pi)):
            p[key] = (c(w + ph) * stride, -max(0.0, -s(w + ph)) * lift)
        p["hip"] = (0, -136 - abs(s(w)) * (12 if action == "run" else 6))
        if action in ("walk", "run"):
            k = 64 if action == "run" else 36
            p["lean"] = 0.34 if action == "run" else 0.1
            p["hl"] = (c(w + math.pi) * k + 10, -138 - abs(s(w)) * 20)
            p["hr"] = (c(w) * k + 10, -138 - abs(c(w)) * 20)
        elif action == "push":
            p.update(hip=(-14, -112 - abs(s(w)) * 5), lean=0.72, hl=(98, -150), hr=(104, -176))
            p["fl"], p["fr"] = (p["fl"][0] - 36, p["fl"][1]), (p["fr"][0] - 36, p["fr"][1])
        elif action == "pull":
            p.update(hip=(-30, -108), lean=-0.45, hl=(52, -142), hr=(62, -156))
        else:  # carry overhead
            p.update(lean=0.14, hl=(-10, -318 + s(w * 2) * 5), hr=(52, -320 + s(w * 2) * 5))
    elif action == "climb":
        w = t * 4.6
        p.update(hip=(-4, -126 - s(w * 2) * 10), lean=0.2, head=-0.12,
                 hl=(64, -292 + s(w) * 52), hr=(86, -282 - s(w) * 52),
                 fl=(24, -18 - max(0, c(w)) * 48), fr=(30, -18 - max(0, -c(w)) * 48))
    elif action in ("hammer", "dig"):
        cyc = (t * 1.25) % 1.0
        up = smooth(cyc / 0.68) if cyc < 0.68 else 1 - smooth((cyc - 0.68) / 0.12)
        ang = lerp(0.55 if action == "dig" else 0.05, -2.25, up)
        hand = (22 + c(ang) * 82, -196 + s(ang) * 82)
        p.update(lean=lerp(0.42, -0.08, up), hip=(0, -124 + (1 - up) * 14), hl=hand,
                 hr=(hand[0] + 8, hand[1] + 6), fl=(-48, 0), fr=(44, 0), tool=ang)
    elif action == "kneel":
        p.update(hip=(-12, -74 + breathe), lean=0.55, hl=(74, -48 + s(t * 3) * 10),
                 hr=(86, -38 - s(t * 3) * 10), fl=(-82, -4), fr=(34, 0), head=0.15)
    elif action == "despair":
        p.update(hip=(-20, -48 + breathe), lean=0.62, hl=(46, -44), hr=(36, -126 + breathe),
                 fl=(54, 0), fr=(78, 0), head=0.45)
    elif action == "fall":
        w = t * 9
        p.update(hip=(0, -96), lean=-0.9, hl=(-60 + s(w) * 30, -250), hr=(30, -270 + c(w) * 34),
                 fl=(70 + s(w) * 20, -60), fr=(96, -18), head=-0.2)
    elif action == "celebrate":
        hop = max(0.0, s(t * 5.2)) * 26
        p.update(hip=(0, -140 - hop), lean=-0.06, hl=(-72, -316 - hop), hr=(80, -320 - hop),
                 fl=(-38, -hop), fr=(40, -hop), head=-0.2)
    elif action == "reach":
        p.update(lean=0.2, hl=(-28, -132), hr=(92, -272 + s(t * 2) * 8), fr=(42, 0), head=-0.15)
    elif action == "think":
        p.update(lean=0.02, hl=(20, -160), hr=(26, -238 + breathe), head=-0.05)
    elif action == "row":
        w = t * 3.6
        p.update(hip=(-16, -58), lean=0.18 + c(w) * 0.38, hl=(48 + s(w) * 44, -96 + c(w) * 18),
                 hr=(56 + s(w) * 44, -90 + c(w) * 18), fl=(58, -6), fr=(74, -6))
    elif action == "lift":  # holding a lantern out
        p.update(lean=0.1, hr=(82, -222 + breathe), hl=(-20, -130))
    return p


TEMPO = 1.45  # animation speed: poses, hits and footsteps all follow it


def blend(a: dict, b: dict, k: float) -> dict:
    out = {}
    for key, vb in b.items():
        va = a.get(key, vb)
        if isinstance(vb, tuple):
            out[key] = (lerp(va[0], vb[0], k), lerp(va[1], vb[1], k))
        else:
            out[key] = lerp(va, vb, k)
    return out


def draw_stickman(canvas, x, y, p: dict, face: int = 1, scale: float = 1.0,
                  body=(244, 242, 255), shade=(176, 170, 214), rim=(255, 220, 170), alpha: float = 1.0):
    """Draws the figure and returns world positions of hands/head for props."""
    canvas.save()
    canvas.translate(x, y)
    canvas.scale(scale * face, scale)
    hip = p["hip"]
    neck = (hip[0] + math.sin(p["lean"]) * TORSO, hip[1] - math.cos(p["lean"]) * TORSO)
    sh = (lerp(neck[0], hip[0], 0.12), lerp(neck[1], hip[1], 0.12))
    hx = neck[0] + math.sin(p["lean"] + p["head"]) * (HEAD + 8)
    hy = neck[1] - math.cos(p["lean"] + p["head"]) * (HEAD + 8)
    elbow_l, hand_l = _ik(sh, p["hl"], UPPER, FORE, 1)
    elbow_r, hand_r = _ik(sh, p["hr"], UPPER, FORE, 1)
    knee_l, foot_l = _ik(hip, p["fl"], THIGH, SHIN, -1)
    knee_r, foot_r = _ik(hip, p["fr"], THIGH, SHIN, -1)
    far, near = rgb(shade, alpha), rgb(body, alpha)
    # far side first for depth
    limb(canvas, [hip, knee_l, foot_l], far, 17)
    limb(canvas, [foot_l, (foot_l[0] + 20, foot_l[1])], far, 14)
    limb(canvas, [sh, elbow_l, hand_l], far, 14)
    limb(canvas, [hip, neck], near, 23)
    limb(canvas, [hip, knee_r, foot_r], near, 18)
    limb(canvas, [foot_r, (foot_r[0] + 21, foot_r[1])], near, 15)
    canvas.drawCircle(hx, hy, HEAD + 4.5, fill(OUTLINE))
    canvas.drawCircle(hx, hy, HEAD, fill(near))
    canvas.drawCircle(hx - 6, hy + 8, HEAD * 0.68, fill(rgb(shade, 0.28 * alpha), 9))
    canvas.drawArc(ltrb(hx - HEAD + 6, hy - HEAD + 6, hx + HEAD - 6, hy + HEAD - 6), -100, 80, False,
                   stroke(rgb(rim, 0.95 * alpha), 6))
    limb(canvas, [sh, elbow_r, hand_r], near, 15)
    for hand, col in ((hand_l, far), (hand_r, near)):
        canvas.drawCircle(hand[0], hand[1], 12, fill(OUTLINE))
        canvas.drawCircle(hand[0], hand[1], 8.5, fill(col))
    canvas.restore()

    def world(pt):
        return (x + pt[0] * scale * face, y + pt[1] * scale)

    return {"hand_l": world(hand_l), "hand_r": world(hand_r), "head": world((hx, hy))}
