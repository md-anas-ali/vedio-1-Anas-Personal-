---
name: make-video
description: Turn a topic or text into a 50-second English 2D stickman MP4 (1080x1920, 30fps) with the fixed pipeline in this repository. Use when asked to make or fix a video.
---

# make-video

The LLM writes only `out/script.json` and `out/storyboard.json`. Fixed code does everything else.
Never hand-write HTML, never generate AI images, never add GSAP, edge-tts or a paid API.

On a phone the normal way is GitHub: Actions → Make video → Run workflow.

## Steps (run from the repository root)

| # | Step | Command | Result |
|---|------|---------|--------|
| 1 | script, then storyboard | `TOPIC="..." python -m pipeline.gateway` | `script.json`, `storyboard.json` |
| 2 | voice and word timing | `python -m pipeline voice` | `voice.wav`, `timing.json` |
| 3 | music | `bash pipeline/acestep_setup.sh DIR`, `DIR/.venv/bin/python pipeline/acestep_gen.py DIR out/music.wav`, then `python -m pipeline music` | `music.wav` |
| 4 | animation, captions, render, mix | `python -m pipeline render` | `video.mp4` |
| 5 | frame check | `python -m pipeline check` | `frames.jpg` |

## Writing by hand (when you are the LLM)

- `script.json`: `{"title": str, "lines": [7-9 short English sentences]}`, 105-125 words.
- `storyboard.json`: `{"scenes": [...]}`, one per line, each with `setting`, `action`, `emotion`, `prop`,
  `keyword`. Allowed values are the lists at the top of `pipeline/write.py`.

## After rendering

Open `out/frames.jpg`. Every scene must show the stickman, a keyword and a caption with nothing cut off.
Fix problems in `pipeline/compose.py` (look) or in the two JSON files (content), then render again.
For HyperFrames commands see the `hyperframes-cli` skill next to this one; use this repository's pinned
`npx hyperframes` (0.10.40), not a newer release.

## Test without keys or models

`FAKE_VOICE=1` replaces the voice with beeps: put the two JSON files in `out/` and run steps 2-5.

Do not send HyperFrames usage notes (`hyperframes events`) and keep HYPERFRAMES_NO_TELEMETRY=1. The skill
text mentions GSAP in places: ignore those parts.
