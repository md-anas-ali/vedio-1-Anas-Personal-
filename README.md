# Topic → MP4 (2D stickman, ইংরেজি, 1080x1920, প্রায় ৫০ সেকেন্ড)

topic → GitHub Actions (CPU) → OpenCode + FreeLLMAPI (শুধু script ও storyboard) → Kokoro → faster-whisper
→ HyperFrames → ACE-Step 1.5 → FFmpeg → MP4

## ভিডিও বানানো (ফোন থেকে)
1. একবার: **Settings → Secrets and variables → Actions → New repository secret**। অন্তত একটা key দিন:
   `GROQ_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`, `CEREBRAS_API_KEY` বা `MISTRAL_API_KEY`
2. **Actions → Make video → Run workflow** → topic লিখুন → সবুজ **Run workflow**
3. সবুজ টিক এলে run-টা খুলুন → নিচে **Artifacts → video** ডাউনলোড করুন (zip-এর ভেতরে `video.mp4`)

`details` artifact-এ frame-এর ছবি, script ও কোন music ব্যবহার হয়েছে তা থাকে।
প্রথমবার ACE-Step music বানাতে অনেক সময় লাগতে পারে; সফল হলে সেটা cache থেকে আবার ব্যবহার হয়।
তাড়া থাকলে music-এ `simple` বাছুন।

## Pin করা ভার্সন ও লাইসেন্স
| অংশ | ভার্সন | লাইসেন্স |
|---|---|---|
| OpenCode | 1.19.6 | MIT |
| FreeLLMAPI | commit `cba628f` | MIT |
| HyperFrames (ও `hyperframes-cli` skill) | 0.10.40 | Apache-2.0 |
| Kokoro / Kokoro-82M | 0.9.4 / `f3ff357` | Apache-2.0 |
| faster-whisper / base.en model | 1.2.1 / `3d3d5de` | MIT |
| ACE-Step 1.5 / model | v0.1.8 / `19671f4` | MIT |
| `simple` music | এই repo-র কোডে তৈরি | তৃতীয় পক্ষের কিছু নেই |

FFmpeg ও espeak-ng Ubuntu-র প্যাকেজ থেকে আসে (নিজস্ব GPL/LGPL লাইসেন্স)। ACE-Step-এর ভেতরের
Python প্যাকেজগুলোর ভার্সন pin করা নেই। পুরোনো ফাইল আছে `archive/`-এ; সেখানকার workflow চলে না।
