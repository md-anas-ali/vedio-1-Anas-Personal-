"""Story-following score: FluidSynth instruments + synthesized ambience/SFX + pedalboard mastering.
Every scene's `intensity` (0..1) drives which instruments play and how hard."""
from __future__ import annotations

import random
import subprocess
import tempfile
import wave
from pathlib import Path

import mido
import numpy as np
from pedalboard import Compressor, HighpassFilter, HighShelfFilter, Limiter, Pedalboard, Reverb
from pedalboard.io import AudioFile

SR = 44100
SOUNDFONT = Path("/usr/share/sounds/sf2/FluidR3_GM.sf2")


def midi_score(scenes, seed, path):
    rng = random.Random(seed)
    root = rng.randrange(45, 52)
    minor, major = [0, 3, 7], [0, 4, 7]
    steps = rng.choice([[0, -4, -2, -5], [0, 5, -4, -2], [0, -2, -4, 1]])
    motif = [rng.choice([0, 1, 2]) for _ in range(8)]
    beat = 60 / rng.randrange(92, 116)
    events = []

    def note(ch, pitch, at, dur, vel):
        events.append((at, "note_on", ch, pitch, int(max(1, min(127, vel)))))
        events.append((at + dur, "note_off", ch, pitch, 0))

    start = 0.0
    for s in scenes:
        end, power = start + s["dur"], float(s.get("intensity", .4))
        at, bar = start, 0
        while at < end - .05:
            length = min(beat * 4, end - at)
            base = root + steps[bar % 4]
            chord = [base + i for i in (minor if s.get("mood") == "sad" else major)]
            for p in chord:
                note(0, p + 12, at, length, 38 + 45 * power)  # strings
            for j in range(int(length / (beat / 2))):
                t = at + j * beat / 2
                note(1, chord[motif[j % 8]] + 24, t, beat * .6, 45 + 35 * power)  # piano
                if power > .3 and j % 2 == 0:
                    note(2, base - 12, t, beat * .8, 55 + 55 * power)  # bass
                if power > .45:
                    note(9, 42, t, .05, 35 + 40 * power)  # hi-hat
                    if j % 8 in (0, 5):
                        note(9, 36, t, .1, 70 + 55 * power)  # kick
                    if j % 8 in (2, 6):
                        note(9, 38, t, .1, 60 + 55 * power)  # snare
                if power > .75:
                    note(3, chord[j % 3] + 12, t, beat * .4, 70 + 40 * power)  # brass
                    note(9, 45, t + beat / 4, .08, 70)  # toms
            if power > .75 and bar == 0:
                note(9, 49, at, 1.5, 110)  # crash
            at += length
            bar += 1
        start = end
    mid = mido.MidiFile(ticks_per_beat=480)
    tr = mido.MidiTrack()
    mid.tracks.append(tr)
    tr.append(mido.MetaMessage("set_tempo", tempo=500000))
    for ch, program in ((0, 48), (1, 0), (2, 33), (3, 61)):
        tr.append(mido.Message("program_change", channel=ch, program=program))
    last = 0
    for at, kind, ch, pitch, vel in sorted(events, key=lambda e: (e[0], e[1] == "note_on")):
        tick = int(at * 960)
        tr.append(mido.Message(kind, channel=ch, note=pitch, velocity=vel, time=tick - last))
        last = tick
    mid.save(path)


def effects(scenes, seed, total):
    rng = np.random.default_rng(seed)
    out = np.zeros(total)

    def add(sig, at):
        i = int(at * SR)
        sig = sig[:max(0, total - i)]
        out[i:i + len(sig)] += sig

    def noise(dur, smooth):
        return np.convolve(rng.normal(0, 1, int(dur * SR)), np.ones(smooth) / smooth, "same")

    def clock(dur):
        return np.arange(int(dur * SR)) / SR

    start = 0.0
    for s in scenes:
        d, x = s["dur"], clock(s["dur"])
        fade = np.clip(np.minimum(x / .6, (d - x) / .6), 0, 1)
        wind, drops = float(s.get("wind", 0)), s.get("particles", {}).get("count", 0) if s.get("particles", {}).get("vy", 0) > 400 else 0
        if wind:
            add(noise(d, 60) * fade * wind * .5 * (1 + .6 * np.sin(x * 1.7)), start)
        if drops:
            add(np.diff(noise(d, 3), prepend=0) * fade * .12, start)
        for e in s.get("sfx", []):
            kind, at = e.get("kind"), start + float(e.get("t", 0))
            if kind in ("hit", "thunder"):
                t = clock(2.0 if kind == "thunder" else .7)
                body = np.sin(2 * np.pi * (45 + 50 * np.exp(-t * 14)) * t) * np.exp(-t * 6)
                tail = noise(len(t) / SR, 80 if kind == "thunder" else 6) * np.exp(-t * (2 if kind == "thunder" else 30))
                add(body * .8 + tail * (2.5 if kind == "thunder" else .5), at)
            elif kind == "whoosh":
                m = noise(.8, 12)
                add(m * np.sin(np.linspace(0, np.pi, len(m))) ** 3 * 1.4, at)
            elif kind == "chime":
                t = clock(1.5)
                for i, f in enumerate((1318, 1661, 1976, 2637)):
                    add(np.sin(2 * np.pi * f * t) * np.exp(-t * 3.5) * .12, at + i * .08)
            else:
                t = clock(.2)
                add(np.sin(2 * np.pi * (400 + 900 * t) * t) * np.exp(-t * 28) * .5, at)
        start += d
    return out


def compose(story, path):
    scenes, seed = story["scenes"], story.get("seed", 1)
    total = int(sum(s["dur"] for s in scenes) * SR)
    with tempfile.TemporaryDirectory() as tmp:
        midi_score(scenes, seed, f"{tmp}/m.mid")
        subprocess.run(["fluidsynth", "-ni", "-q", "-g", "0.7", "-r", str(SR), "-F", f"{tmp}/m.wav", str(SOUNDFONT), f"{tmp}/m.mid"],
                       check=True, capture_output=True)
        with AudioFile(f"{tmp}/m.wav") as f:
            music = f.read(f.frames).mean(0)
    mix = np.zeros(total)
    mix[:min(total, len(music))] += music[:total]
    mix += effects(scenes, seed, total) * .55
    board = Pedalboard([HighpassFilter(35), HighShelfFilter(4000, gain_db=4), Reverb(room_size=.35, wet_level=.12, dry_level=.9),
                        Compressor(threshold_db=-16, ratio=2.5), Limiter(threshold_db=-1.5)])
    out = board(mix.astype(np.float32), SR)
    out *= .9 / max(1e-6, np.abs(out).max())
    out[-SR:] *= np.linspace(1, 0, SR)
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(SR)
        f.writeframes((out * 32767).astype(np.int16).tobytes())
