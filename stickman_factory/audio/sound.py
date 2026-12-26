"""Procedural score and sound effects, timed from the same beats and animation cycles the renderer uses."""
from __future__ import annotations

import json
import math
import subprocess
import wave
from pathlib import Path

import numpy as np
from scipy.signal import butter, fftconvolve, sosfilt

from ..render.rig import TEMPO

SR = 48000


def _t(dur):
    return np.arange(int(dur * SR)) / SR


def _filt(x, kind, freq):
    return sosfilt(butter(2, freq, kind, fs=SR, output="sos"), x)


def _add(mix, at, sig, gain=1.0, pan=0.0):
    i = int(at * SR)
    if i < 0 or i >= len(mix):
        return
    sig = sig[: len(mix) - i]
    mix[i:i + len(sig), 0] += sig * gain * min(1.0, 1 - pan)
    mix[i:i + len(sig), 1] += sig * gain * min(1.0, 1 + pan)


def _note(midi, dur, kind):
    f = 440 * 2 ** ((midi - 69) / 12)
    t = _t(dur)
    if kind == "pad":
        sig = sum(np.sin(2 * np.pi * f * d * t + d * 7) + 0.3 * np.sin(4 * np.pi * f * d * t) for d in (0.997, 1.0, 1.004)) / 3
        env = np.minimum(1, t / 0.9) * np.minimum(1, (dur - t) / 0.9)
    elif kind == "piano":
        sig = sum(np.sin(2 * np.pi * f * h * t) * np.exp(-t * (1.6 + h)) / h ** 1.4 for h in (1, 2, 3, 4))
        env = np.minimum(1, t / 0.004) * np.minimum(1, (dur - t) / 0.05)
    else:  # bass
        sig = np.sin(2 * np.pi * f * t) + 0.25 * np.sin(4 * np.pi * f * t)
        env = np.minimum(1, t / 0.02) * np.exp(-t * 1.4) * np.minimum(1, (dur - t) / 0.05)
    return (sig * np.clip(env, 0, 1)).astype(np.float32)


def _kick():
    k = _t(0.32)
    return (np.sin(2 * np.pi * (48 * k + 5.0 * (1 - np.exp(-k * 28)))) * np.exp(-k * 9)).astype(np.float32)


def music(beats, seed, total):
    """Fast electronic / hip-hop score; the arrangement follows each story beat."""
    rng = np.random.default_rng(seed)
    n = int(total * SR)
    drums = np.zeros((n, 2), np.float32)
    tonal = np.zeros((n, 2), np.float32)
    root = int(rng.integers(36, 43))
    progressions = ([0, -4, -2, -5], [0, 5, -4, -2], [0, -2, -4, -5], [0, 3, -2, -5])
    prog = progressions[int(rng.integers(len(progressions)))]
    bpm = float(rng.integers(132, 148))
    step = 60 / bpm / 4  # sixteenth note
    kicks = ([0, 7, 10], [0, 6, 10], [0, 3, 10, 11], [0, 8, 11])[int(rng.integers(4))]
    riff = [int(x) for x in rng.choice([0, 3, 5, 7, 10, 12, 15], 8)]
    # (drums, bass, lead)
    levels = {"intro": (.55, .45, .7), "work": (.85, .8, .85), "fail": (1.0, 1.0, .5),
              "despair": (.3, .75, .4), "insight": (.35, .4, .75), "push": (1.0, 1.0, 1.0),
              "triumph": (1.0, .9, 1.0)}
    kick = _kick()
    pumps = []
    for i in range(int(total / step) + 1):
        at = i * step
        bar, pos = divmod(i, 16)
        b = next((x for x in beats if x["start"] <= at < x["end"]), beats[-1])
        d, bass, lead = levels[b["role"]]
        chord = prog[(bar // 2) % 4]
        if pos in kicks and d > .32:
            _add(drums, at, kick, 0.55 * d)
            pumps.append(at)
        if pos in (4, 12):
            t = _t(0.22)
            clap = _filt(rng.standard_normal(len(t)), "bandpass", [900, 6000]) * np.exp(-t * 22)
            _add(drums, at, clap.astype(np.float32), 0.17 * max(d, .4))
        rolls = 2 if (bar % 4 == 3 and pos >= 12 and d > .6) else 1
        if pos % 2 == 0 or d > .8:
            for r in range(rolls):
                hat = _filt(rng.standard_normal(int(0.05 * SR)), "highpass", 7000) * np.exp(-_t(0.05) * 85)
                _add(drums, at + r * step / 2, hat.astype(np.float32), 0.055 * d * (1.0 if pos % 4 == 2 else 0.6), 0.3)
        if pos in kicks:  # 808-style bass follows the kick pattern
            t = _t(step * 4)
            f = 440 * 2 ** ((root + chord - 69) / 12)
            tone = np.tanh(1.6 * np.sin(2 * np.pi * f * t)) * np.exp(-t * 2.2) * np.minimum(1, t / 0.008)
            tone *= np.minimum(1, (step * 4 - t) / 0.03)
            _add(tonal, at, tone.astype(np.float32), 0.2 * bass)
        if pos % 2 == 0:  # plucked synth riff
            note = root + 24 + chord + riff[(pos // 2) % 8] + (12 if b["role"] == "triumph" and pos >= 8 else 0)
            t = _t(step * 1.8)
            f = 440 * 2 ** ((note - 69) / 12)
            saw = sum(np.sin(2 * np.pi * f * h * t) / h for h in range(1, 7)) * np.exp(-t * 11)
            saw *= np.minimum(1, t / 0.004)
            _add(tonal, at, saw.astype(np.float32), 0.085 * lead, 0.35 if pos % 4 else -0.35)
        if pos == 0:
            for iv in (0, 3, 7):
                _add(tonal, at, _note(root + 24 + chord + iv, step * 16 + 0.3, "pad"), 0.035, (iv - 3) * 0.1)
    pump = np.ones(n, np.float32)  # duck the tonal parts under each kick
    shape = (1 - 0.55 * np.exp(-_t(0.25) * 16)).astype(np.float32)
    for at in pumps:
        i = int(at * SR)
        seg = pump[i:i + len(shape)]
        np.minimum(seg, shape[: len(seg)], out=seg)
    return (drums + tonal * pump[:, None]) * 0.9


def sfx(beats, actions, seed, total):
    rng = np.random.default_rng(seed + 9)
    mix = np.zeros((int(total * SR), 2), np.float32)

    def noise(d):
        return rng.standard_normal(int(d * SR))

    def thud(low=55):
        t = _t(0.45)
        return (np.sin(2 * np.pi * low * t) * np.exp(-t * 9) + _filt(noise(0.45), "lowpass", 900) * np.exp(-t * 18)).astype(np.float32)

    def clink():
        t = _t(0.3)
        return (sum(np.sin(2 * np.pi * f * t) for f in (1240, 2130, 3370)) / 3 * np.exp(-t * 17) + _filt(noise(0.3), "highpass", 2000) * np.exp(-t * 60)).astype(np.float32)

    def step():
        return (_filt(noise(0.11), "bandpass", [180, 1500]) * np.exp(-_t(0.11) * 40)).astype(np.float32)

    def splash():
        t = _t(0.7)
        return (_filt(noise(0.7), "bandpass", [400, 3500]) * np.minimum(1, t / 0.08) * np.exp(-t * 6)).astype(np.float32)

    for i, (b, act) in enumerate(zip(beats, actions)):
        s, d = b["start"], b["end"] - b["start"]
        ramp = np.clip(np.minimum(_t(d + 0.6) / 0.6, (d + 0.6 - _t(d + 0.6)) / 0.6), 0, 1)
        if b["weather"] == "rain":
            _add(mix, s - 0.3, (_filt(noise(d + 0.6), "bandpass", [900, 7000]) * ramp).astype(np.float32), 0.075 * (0.4 + b["storm"]))
        if b["weather"] in ("wind", "snow") or b["storm"] > 0.6:
            swell = 0.65 + 0.35 * np.sin(_t(d + 0.6) * 2.1)
            _add(mix, s - 0.3, (_filt(noise(d + 0.6), "bandpass", [150, 750]) * ramp * swell).astype(np.float32), 0.17 * (0.3 + b["storm"]))
        if b["weather"] == "rain" and b["storm"] > 0.6:
            x = 1.1
            while x < d:
                t = _t(2.2)
                rumble = _filt(noise(2.2), "lowpass", 170) * np.minimum(1, t / 0.05) * np.exp(-t * 1.7)
                _add(mix, s + x + 0.18, rumble.astype(np.float32), 0.9)
                x += 3.4
        if i:
            t = _t(0.6)
            sweep = _filt(noise(0.6), "bandpass", [500, 3000]) * np.sin(np.pi * t / 0.6) ** 2
            _add(mix, s - 0.3, sweep.astype(np.float32), 0.11)
        if act in ("walk", "run", "push", "carry") and not (act == "walk" and abs(b["p1"] - b["p0"]) < .01):
            rate = {"walk": 5.6, "run": 10.5, "push": 4.2, "carry": 4.6}[act]
            x, k = math.pi / rate / TEMPO, 0
            while x < d:
                _add(mix, s + x, step(), 0.22, 0.2 if k % 2 else -0.2)
                x += math.pi / rate / TEMPO
                k += 1
        if act in ("hammer", "dig"):
            x = 0.8 / 1.25 / TEMPO
            while x < d:
                _add(mix, s + x, thud(75), 0.45)
                _add(mix, s + x, clink(), 0.22)
                x += 1 / 1.25 / TEMPO
        if act == "climb":
            x = 0.34 / TEMPO
            while x < d:
                _add(mix, s + x, step(), 0.3)
                x += math.pi / 4.6 / TEMPO
        if act == "row":
            x = 0.4 / TEMPO
            while x < d:
                _add(mix, s + x, splash(), 0.14)
                x += math.tau / 3.6 / TEMPO
        if act == "fall":
            _add(mix, s + 0.05, thud(45), 0.85)
        if b["role"] == "insight":
            t = _t(2.0)
            for j, f in enumerate((880, 1318.5, 1760)):
                _add(mix, s + 0.25 + j * 0.16, (np.sin(2 * np.pi * f * t) * np.exp(-t * 2.4)).astype(np.float32), 0.085, (j - 1) * 0.4)
        if b["role"] == "triumph":
            t = _t(1.6)
            rise = _filt(noise(1.6), "highpass", 1500) * (t / 1.6) ** 3
            _add(mix, s - 1.6, rise.astype(np.float32), 0.14)
            _add(mix, s, thud(40), 0.7)
    return mix


def mixdown(beats, clips, actions, seed, out: Path, style: str = "cinematic", use_extras: bool = True) -> str:
    total = beats[-1]["end"]
    from . import extras  # late import: extras builds on this module

    bed, used = extras.make_music(style, beats, seed, total, use_extras)
    fx = sfx(beats, actions, seed, total)
    voice = np.zeros_like(bed)
    for b, clip in zip(beats, clips):
        if len(clip):
            peak = float(np.abs(clip).max()) or 1.0
            _add(voice, b["start"] + 0.3, _filt(clip / peak, "highpass", 80).astype(np.float32), 0.75)
    env = np.abs(voice).max(1)
    win = int(0.25 * SR)
    env = np.convolve(env, np.ones(win) / win, "same")
    duck = 1 - 0.62 * np.clip(env / 0.06, 0, 1)
    final = bed * duck[:, None] + fx * (0.45 + 0.55 * duck[:, None]) + voice
    fade = np.clip((total - _t(total)[: len(final)]) / 0.8, 0, 1)
    final *= fade[:, None]
    final = np.tanh(extras.master(final, use_extras) * 1.1) * 0.9
    raw = out.with_suffix(".raw.wav")
    with wave.open(str(raw), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(final, -1, 1) * 32767).astype(np.int16).tobytes())
    target = "loudnorm=I=-14:TP=-1.5:LRA=11"
    log = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(raw), "-af", target + ":print_format=json", "-f", "null", "-"],
                         capture_output=True, text=True, check=True).stderr
    m = json.loads(log[log.rfind("{"):])
    second = (f"{target}:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}"
              f":measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(raw), "-af", second, "-ar", str(SR), str(out)], check=True)
    raw.unlink()
    return used
