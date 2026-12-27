# Topic → MP4 (2D stickman, ইংরেজি, 1080x1920, প্রায় ৫০ সেকেন্ড)

AI গল্প ও পরিচালনা করে (scene.json), কোড সেটাকে ভিডিও বানায়:

topic বা paste করা JSON → যাচাই → Kokoro → faster-whisper → ACE-Step 1.5 → Skia renderer → FFmpeg → MP4

## ভিডিও বানানো (ফোন থেকে)

### পথ ১: শুধু topic (স্বয়ংক্রিয়)
1. একবার: **Settings → Secrets and variables → Actions → New repository secret**। অন্তত একটা key দিন:
   `GROQ_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`, `CEREBRAS_API_KEY` বা `MISTRAL_API_KEY`
2. **Actions → Make video → Run workflow** → topic লিখুন → সবুজ **Run workflow**

### পথ ২: অন্য chat দিয়ে JSON
1. [AI_GUIDE.md](AI_GUIDE.md) খুলে পুরোটা copy করুন, যেকোনো AI chat-এ paste করে নিচে topic লিখুন।
2. AI যে JSON দেবে, সেটা **Run workflow**-এর `scene_json` ঘরে paste করুন (topic খালি থাকুক)। কোনো key লাগে না।
3. ভুল থাকলে run লাল হবে, আর run-এর **Summary**-তে একটা লেখা থাকবে। সেটা copy করে AI-কে দিন, নতুন JSON নিন।

JSON খুব বড় হলে (প্রায় ৬০,000 অক্ষরের বেশি) ঘরে ধরবে না: তখন রিপোতে `examples/my.json` নামে file বানিয়ে
ঘরে শুধু ওই নামটা লিখুন। পরীক্ষার জন্য: `examples/lighthouse.json`, `examples/moon-jump.json`।

সবুজ টিক এলে run-টা খুলুন → নিচে **Artifacts → video** ডাউনলোড করুন। `details`-এ frame-এর ছবি ও `scene.json` থাকে।
প্রথমবার ACE-Step music বানাতে অনেক সময় লাগতে পারে; তাড়া থাকলে music-এ `simple` বাছুন।

## Pin করা ভার্সন ও লাইসেন্স
| অংশ | ভার্সন | লাইসেন্স |
|---|---|---|
| OpenCode | 1.19.6 | MIT |
| FreeLLMAPI | commit `cba628f` | MIT |
| skia-python (renderer) | 144.0.post2 | BSD-3-Clause |
| pybind11 / av | 3.1.0 / 16.1.0 | BSD-3-Clause |
| Kokoro / Kokoro-82M | 0.9.4 / `f3ff357` | Apache-2.0 |
| faster-whisper / base.en model | 1.2.1 / `3d3d5de` | MIT |
| ACE-Step 1.5 / model | v0.1.8 / `19671f4` | MIT |
| `simple` music | এই repo-র কোডে তৈরি | তৃতীয় পক্ষের কিছু নেই |

FFmpeg ও espeak-ng Ubuntu-র প্যাকেজ থেকে আসে (নিজস্ব GPL/LGPL লাইসেন্স)। ACE-Step-এর ভেতরের
Python প্যাকেজগুলোর ভার্সন pin করা নেই। পুরোনো ফাইল আছে `archive/`-এ; সেখানকার workflow চলে না।
