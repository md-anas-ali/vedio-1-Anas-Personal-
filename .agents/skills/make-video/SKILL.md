---
name: make-video
description: Turn a topic into a 50-second English 2D stickman MP4 (1080x1920, 30fps) by writing scene.json. Use when asked to make or fix a video in this repository.
---

# make-video

You write one file, `out/scene.json`, following `AI_GUIDE.md`. Fixed code does everything else.
Never write drawing code for a video, generate AI images, or add GSAP, edge-tts or a paid API.

| # | Step | Command |
|---|------|---------|
| 1 | AI writes (auto) | `TOPIC="..." python -m pipeline.gateway` |
| 1 | or check your own JSON | `SCENE_JSON=my.json python -m pipeline paste` |
| 2 | voice and word timing | `python -m pipeline voice` |
| 3 | music | `python -m pipeline music` (ACE-Step first if wanted: `pipeline/acestep_setup.sh`) |
| 4 | render and mix | `python -m pipeline render` |
| 5 | frame check | `python -m pipeline check`, then look at `out/frames.jpg` |

Test without models or keys: `FAKE_VOICE=1` replaces the voice with beeps.
