"""Optional music styles and add-on software. Nothing here is required: a missing tool means the built-in path."""
from __future__ import annotations

import importlib.util
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from .sound import SR, _add, _filt, _note, _t, music as cinematic

STYLES = ["cinematic", "beat"]
MUSIC_DIR = Path(__file__).resolve().parents[2] / "assets" / "music"
SOUNDFONTS = ["/usr/share/sounds/sf2/FluidR3_GM.sf2", "/usr/share/sounds/sf2/default-GM.sf2"]
ENERGY = {"intro": .6, "work": .8, "fail": 1.0, "despair": .45, "insight": .4, "push": .9, "triumph": 1.0}


def available() -> dict:
    return {"fluidsynth": bool(shutil.which("fluidsynth") and importlib.util.find_spec("mido")
                               and any(Path(p).exists() for p in SOUNDFONTS)),
            "pedalboard": importlib.util.find_spec("pedalboard") is not None,
            "own_music": sorted(p.name for p in MUSIC_DIR.glob("*") if p.suffix.lower() in (".mp3", ".wav", ".ogg", ".m4a"))}


def arrangement(beats, seed, total):
    """A fast electronic / hip-hop beat as note events: (time, instrument, midi note, length, level)."""
    rng = np.random.default_rng(seed)
    bpm = float(rng.integers(124, 141))
    step = 60 / bpm / 4
    root = int(rng.integers(33, 41))
    progression = [[0, 8, 3, 10], [0, 0, 8, 10], [0, 5, 8, 7], [0, 3, 10, 8]][int(rng.integers(4))]
    kicks = [[0, 7, 10], [0, 3, 10], [0, 6, 8, 11], [0, 10, 13]][int(rng.integers(4))]
    arp = [int(x) for x in rng.choice([0, 3, 7, 10, 12, 15], 8)]
    events = []
    for n in range(int(total / step) + 1):
        t = n * step
        b = next((x for x in beats if x["start"] <= t < x["end"]), beats[-1])
        e, pos = ENERGY[b["role"]], n % 16
        chord = root + progression[(n // 16) % 4]
        if pos in kicks and e > .5:
            events.append((t, "kick", 36, .3, e))
        if pos in (4, 12) and e > .5:
            events.append((t, "snare", 38, .2, e))
        if e > .4 and (pos % 2 == 0 or (e >= .9 and pos > 11)):
            events.append((t, "hat", 42, .05, e * (1.0 if pos % 4 == 0 else .6)))
        if pos in kicks or pos == 0:
            events.append((t, "bass", chord, step * 3, e))
        if pos % 2 == 0 and (e >= .6 or pos % 8 == 0):
            events.append((t, "lead", chord + 24 + arp[(pos // 2) % 8], step * 2, e))
        if pos == 0:
            events += [(t, "pad", chord + 12 + iv, step * 16, e) for iv in (0, 3, 7)]
    return events, bpm


def beat_synth(beats, seed, total):
    events, _ = arrangement(beats, seed, total)
    rng = np.random.default_rng(seed + 1)
    mix = np.zeros((int(total * SR), 2), np.float32)
    k = _t(.3)
    kick = (np.sin(2 * np.pi * (48 * k + 6 * (1 - np.exp(-k * 20)))) * np.exp(-k * 10)).astype(np.float32)
    snare = (_filt(rng.standard_normal(int(.22 * SR)), "bandpass", [900, 6000]) * np.exp(-_t(.22) * 22)).astype(np.float32)
    hat = (_filt(rng.standard_normal(int(.05 * SR)), "highpass", 7000) * np.exp(-_t(.05) * 90)).astype(np.float32)
    for at, inst, note, length, level in events:
        if inst == "kick":
            _add(mix, at, kick, .5 * level)
        elif inst == "snare":
            _add(mix, at, snare, .24 * level)
        elif inst == "hat":
            _add(mix, at, hat, .07 * level, .3)
        elif inst == "bass":
            _add(mix, at, _note(note, length + .1, "bass"), .24 * level)
        elif inst == "lead":
            _add(mix, at, _note(note, length + .2, "piano"), .09 * level, -.25)
        else:
            _add(mix, at, _note(note, length + .9, "pad"), .035, (note % 3 - 1) * .3)
    return mix


def beat_fluid(beats, seed, total):
    """Same arrangement played with sampled instruments and a drum kit."""
    import mido

    events, bpm = arrangement(beats, seed, total)
    channels = {"bass": (0, 38), "lead": (1, 81), "pad": (2, 89)}  # General MIDI programs
    ticks = lambda s: int(round(s * bpm / 60 * 480))
    messages = [(0, mido.Message("program_change", channel=c, program=p)) for c, p in channels.values()]
    for at, inst, note, length, level in events:
        ch = channels.get(inst, (9, 0))[0]
        velocity = int(40 + 75 * level)
        messages.append((ticks(at), mido.Message("note_on", channel=ch, note=note, velocity=velocity)))
        messages.append((ticks(at + length), mido.Message("note_off", channel=ch, note=note, velocity=0)))
    track = mido.MidiTrack([mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(bpm), time=0)])
    last = 0
    for tick, msg in sorted(messages, key=lambda m: (m[0], m[1].type == "note_on")):
        track.append(msg.copy(time=tick - last))
        last = tick
    song = mido.MidiFile(ticks_per_beat=480)
    song.tracks.append(track)
    with tempfile.TemporaryDirectory() as tmp:
        midi, wav = Path(tmp) / "a.mid", Path(tmp) / "a.wav"
        song.save(midi)
        font = next(p for p in SOUNDFONTS if Path(p).exists())
        subprocess.run(["fluidsynth", "-ni", "-g", "0.6", "-r", str(SR), "-F", str(wav), font, str(midi)],
                       check=True, capture_output=True, timeout=180)
        return _fit(_decode(wav), total, loop=False)


def _decode(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"],
                         check=True, capture_output=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2).copy()


def _fit(sig, total, loop=True):
    n = int(total * SR)
    if not len(sig):
        raise ValueError("empty audio")
    if loop and len(sig) < n:
        sig = np.tile(sig, (n // len(sig) + 1, 1))
    out = np.zeros((n, 2), np.float32)
    out[: min(n, len(sig))] = sig[:n]
    peak = float(np.abs(out).max()) or 1.0
    return out * (0.6 / peak)


def make_music(style, beats, seed, total, use_extras=True):
    """Returns (stereo array, label). Falls back to the built-in synth whenever an add-on fails."""
    tools = available() if use_extras else {"fluidsynth": False, "own_music": []}
    if style == "own" and tools["own_music"]:
        name = tools["own_music"][seed % len(tools["own_music"])]
        try:
            return _fit(_decode(MUSIC_DIR / name), total), f"own:{name}"
        except Exception as exc:
            print(f"could not use {name} ({type(exc).__name__}); using built-in music")
    if style == "cinematic":
        return cinematic(beats, seed, total), "cinematic:built-in"
    if tools["fluidsynth"]:
        try:
            return beat_fluid(beats, seed, total), "beat:fluidsynth"
        except Exception as exc:
            print(f"FluidSynth failed ({type(exc).__name__}); using built-in music")
    return beat_synth(beats, seed, total), "beat:built-in"


def master(signal, use_extras=True):
    """Gentle glue compression and limiting when pedalboard is installed."""
    if not (use_extras and available()["pedalboard"]):
        return signal
    from pedalboard import Compressor, Limiter, Pedalboard

    board = Pedalboard([Compressor(threshold_db=-16, ratio=2.0, attack_ms=12, release_ms=180), Limiter(threshold_db=-1.5)])
    return board(signal.astype(np.float32).T, SR).T
