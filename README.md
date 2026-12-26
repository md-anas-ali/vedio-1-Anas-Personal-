# Stickman Video Factory (v3)

Topic দিন (বা ফাঁকা রাখুন) → 1080×1920, 30 FPS motivational video।

## চালানোর নিয়ম
1. এই ফোল্ডারের সব ফাইল আপনার GitHub repository-তে রাখুন (পুরনো `stickman_factory/`, `scripts/`, workflow মুছে)।
2. Settings → Actions → General → Workflow permissions → **Read and write**।
3. (সুপারিশ) Settings → Secrets and variables → Actions-এ `GEMINI_API_KEY` বা `GROQ_API_KEY` দিন।
4. Actions → *Stickman Video Factory* → **Run workflow** → Topic লিখুন।
5. ভিডিও পাবেন Releases-এ এবং run-এর Artifacts-এ।

## Key থাকলে আর না থাকলে
| | Key আছে | Key নেই |
|---|---|---|
| গল্প/স্ক্রিপ্ট | AI প্রতিবার নতুন লেখে | বিল্ট-ইন বাক্যভাণ্ডার থেকে নতুন বিন্যাস (সীমিত) |
| Topic | গল্পে পুরোটা প্রভাব ফেলে | শিরোনাম + keyword দিয়ে জগৎ/কিছু লাইন বাছাই |

AI ব্যর্থ হলে বিল্ট-ইন writer ব্যবহার হয়; `story.json`-এর `source` আর `llm_error` দেখলে বোঝা যায়।

## ঐচ্ছিক সুবিধা (Run workflow-এ বাছাই করুন)
| Option | কী করে |
|---|---|
| music: `beat` | দ্রুত ইলেকট্রনিক/হিপ-হপ (নমুনার ধাঁচ) |
| music: `cinematic` | নরম piano ও pad |
| music: `auto` | পালা করে বদলায় (default) |
| quality: `high` | follow-through, motion blur, physics ভাঙা টুকরো ও confetti (pymunk), আলোর আভা (OpenCV); ২–৩ গুণ ধীর |
| art: `rich` / `flat` | পাতাওয়ালা গাছ, শিকড়, মাটির টেক্সচার (default `rich`) |
| music: `own` | `assets/music/`-এ রাখা আপনার ফাইল |
| voice: `off` | কণ্ঠ ছাড়া, শুধু caption |
| extras | FluidSynth (sampled যন্ত্র ও drum kit), pedalboard (mastering); না থাকলেও ভিডিও হবে |

## ভেতরে কী আছে
- ৭টি জগৎ: পাহাড়, পাথর, দেয়াল, সেতু, লণ্ঠন, সুড়ঙ্গ, সমুদ্র
- ৫টি গল্প-কাঠামো (AI হলে নিজের মতো ক্রম)
- Voice: edge-tts (neural); না পেলে espeak-ng (যান্ত্রিক, warning দেখায়)
- Music: দ্রুত electronic/hip-hop beat। Run workflow-এ `voice`: `off` (ডিফল্ট, নমুনার মতো) বা `auto` (voiceover)
- Music ও SFX কোড দিয়ে তৈরি, তাই আলাদা asset লাগে না
- Anti-Repetition: `stickman_factory/state/history.json`
- QA: size, FPS, duration, A/V sync, loudness, peak, black/frozen frame → `qa_report.json`

## নিজের কম্পিউটারে (ঐচ্ছিক)
`pip install -r requirements.txt` তারপর `python -m stickman_factory.cli --topic "ধৈর্য"` (লাগবে ffmpeg, fonts-noto-core)।

## Free scene engine (no fixed worlds)
Actions -> Free Scene Factory -> Run workflow. Needs GEMINI_API_KEY or GROQ_API_KEY.
Local test without a key: python -m stickman_factory.free.director --scene stickman_factory/free/samples/neon_gear.json
