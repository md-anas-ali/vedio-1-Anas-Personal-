---
name: make-video
description: Make a parable video in this project (FreeLLMAPI plans, you draw the pictures, ffmpeg builds the MP4). Use when the user asks to make a video.
---

Run every command from the project root. Use `python3` if `python` is not found. Reply to the user in simple Bangla.

1. Setup, only if `freellmapi/server/dist/index.js` is missing: `python scripts/setup_local.py`.
   If `keys.env` has no key, ask the user to fill it in. Never print or commit the keys.
2. Ask for the topic (blank = you choose) and language (en by default, bn if they want Bangla), if not already given.
3. Plan and voice: `python scripts/run_with_gateway.py python -m parable_factory plan --lang en --topic "..."`
   To resume an unfinished video, skip this step (it starts a new video).
4. `python -m parable_factory jobs` writes `outputs/run/image_jobs.json`.
5. For each job in order, skipping files that already exist:
   - Use Antigravity's built-in image generator (the `generate_image` tool) with the job's `prompt`, exactly.
     Pass the `reference` file as the input image. No separate API key or Colab GPU is needed for this.
     Never draw the picture with code, SVG or placeholders, and never take it from the web. If the tool is not
     available, stop and tell the user.
   - The tool saves into its own artifacts folder; copy the picture from there to the job's `file` path.
   - Ask for a vertical 9:16 image at the highest size available.
   - Look at the result. Redraw if the character or style changed, limbs are broken, or there is any text in it.
   - Save it as a real PNG at the job's `file` path (convert with Pillow if the tool gave a JPEG).
   Draw the first picture, then run step 6 on it before drawing the rest. If it cannot come out vertical and at least
   720x1280, stop and tell the user. Do not stretch or pad a picture to get past the check.
   If the image quota runs out, stop and say how many are left; finished pictures are kept.
6. `python -m parable_factory check` lists missing or wrong pictures (all others are "missing" after just one).
7. `python scripts/run_with_gateway.py python -m parable_factory code`
8. `python -m parable_factory assemble`
9. Watch a few frames of `outputs/run/final.mp4`, check the Bangla text is joined correctly, then tell the user the path.
