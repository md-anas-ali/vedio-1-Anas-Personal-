# Parable Factory

AI-only 2D cut-out parable videos: Gemini plans -> Colab GPU (ComfyUI + Qwen-Image-Edit-2511) draws -> ffmpeg builds the MP4.

Run: Actions -> "Parable Factory (FreeLLMAPI + Antigravity + Qwen)" -> Run workflow.

কে কী করে: FreeLLMAPI/Gemini গল্প লেখে -> Antigravity (`agy`, FreeLLMAPI-র মডেল দিয়ে চলে) ছবির বর্ণনা ঘষেমেজে দেয় -> Qwen (Colab GPU) ছবি আঁকে -> শেষ MP4 Antigravity বানায় (কোড ও ffmpeg দিয়ে; ব্যর্থ হলে সরাসরি)। Antigravity ব্যর্থ হলে আগের বর্ণনাতেই ভিডিও হয়।

## নিজের কম্পিউটারে: FreeLLMAPI + Antigravity (Colab লাগে না)
1. ইনস্টল করুন: Python 3.12, Node 22, Git, ffmpeg, Antigravity।
2. এই ফোল্ডারটি Antigravity-তে খুলুন।
3. টার্মিনালে একবার: `python scripts/setup_local.py`
4. `keys.env` ফাইলে অন্তত একটি key দিন (একাধিক হলে কমা দিয়ে)। এই ফাইল কাউকে দেবেন না।
5. এজেন্টকে লিখুন: `make-video skill দিয়ে ইংরেজিতে একটি ভিডিও বানাও, বিষয়: ধৈর্য`

ভিডিও পাবেন `outputs/run/final.mp4`। ছবির কোটা শেষ হলে পরে "আগের ভিডিওটা শেষ করো" লিখুন।

## GitHub Actions-এ Antigravity (পরীক্ষামূলক)
1. Secrets-এ `AGY_GEMINI_API_KEY` দিন: billing চালু আছে এমন একটি AI Studio key। API দিয়ে ছবি বানানো ফ্রি নয়।
2. Actions -> "Parable Factory (Antigravity)" -> Run workflow। প্রথমে `test_only` টিক রাখুন: মাত্র ১টি ছবি হবে।
3. `pictures` artifact-এর ছবি ও AI Studio-র খরচ দেখে ঠিক লাগলে `test_only` তুলে আবার চালান।

`test_only` তুলে চালালে নতুন গল্প থেকে শুরু হয়। API key দিয়ে `agy` ছবি বানাতে পারে কি না এখনো যাচাই হয়নি।

## কোড দিয়ে অ্যানিমেশন (ফ্রি, AI ছবি বা key লাগে না)
Actions -> "Parable Animation (code, free)" -> Run workflow। `language`: ডিফল্ট `en` (ইংরেজি), চাইলে `bn` (বাংলা)। ভিডিও `animation-...` artifact-এ পাবেন।
এখন একটি গল্পই আছে (বাঁশের নীরব বছর), পুরোটা `animation/render.py`-তে লেখা। নতুন গল্প মানে নতুন দৃশ্যের কোড।
শব্দে বাতাস, বৃষ্টি, বাজ ও হালকা সুর আছে; কণ্ঠে বর্ণনা নেই।

## Secrets (Settings -> Secrets and variables -> Actions)
| Name | কী |
|---|---|
| `GEMINI_API_KEY` | AI Studio key (একাধিক হলে কমা দিয়ে) |
| `GPU_RUNNER_PAT` | Fine-grained PAT, শুধু এই repo, **Administration: Read and write** |
| `COLAB_CLIENT_ID`, `COLAB_CLIENT_SECRET`, `COLAB_REFRESH_TOKEN` | নিচে দেখুন |
| `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `CEREBRAS_API_KEY`, `MISTRAL_API_KEY` | ঐচ্ছিক; FreeLLMAPI এগুলো ঘুরিয়ে ব্যবহার করে (কমা দিয়ে একাধিক) |
| `FREELLM_EXTRA_JSON` | ঐচ্ছিক FreeLLMAPI config (customProviders) |
| `LLM_BASE_URL`, `LLM_API_KEY` | ঐচ্ছিক; FreeLLMAPI চালু না হলে ব্যবহৃত অন্য OpenAI-compatible endpoint |

প্ল্যান ধাপে FreeLLMAPI নিজে থেকে চালু হয়। `auto` মডেল ব্যবহার হয় না: দ্বিতীয় সেরা মডেল আগে, ব্যর্থ হলে পরেরটা, সবচেয়ে সেরাটা সবার শেষে। ভুল key (401/403) health check-এ বাদ যায়। গান থাকলে আগে Gemini সরাসরি শোনে।

Variables (ঐচ্ছিক): `COLAB_QUOTA_PROJECT`, `COLAB_ACCELERATOR`, `GEMINI_MODEL`, `LLM_MODEL`.

## Colab OAuth (একবার)
1. Google Cloud project-এ Colab API (`colaboratory.googleapis.com`) চালু করুন।
2. OAuth client (type: Desktop app) বানিয়ে `client_secret.json` নামান। Consent screen "Testing" অবস্থায় থাকলে refresh token ৭ দিন পরে বাতিল হয়।
3. নিজের কম্পিউটারে:
```
pip install google-auth-oauthlib
python -c "from google_auth_oauthlib.flow import InstalledAppFlow as F; print(F.from_client_secrets_file('client_secret.json',['https://www.googleapis.com/auth/colaboratory']).run_local_server(port=0).refresh_token)"
```
4. প্রথম রানে quota project সংক্রান্ত 403 এলে `COLAB_QUOTA_PROJECT` variable-এ project ID দিন।

## জানা সীমাবদ্ধতা
- মডেল (প্রায় ২০-৩০ GB) প্রথম রানে Hugging Face থেকে নেমে `model-cache-v1` release-এ জমা হয়; পরের রানগুলো release থেকে নেয়।
- Free T4-এর সিস্টেম RAM কম (~১২ GB), তাই memory শেষ হয়ে যেতে পারে। High-RAM runtime নিরাপদ।
- Free Colab-এ notebook UI এড়িয়ে remote runner চালানো Google-এর ব্যবহারবিধিতে আটকাতে পারে; আগে Colab FAQ দেখে নিন। Pro / compute units নিরাপদ।
- নড়াচড়া = একেকটি সিনের ১-৩টি AI ছবি, cross-fade ও ধীর camera zoom। হাত-পা ধরে ধরে animation নয়।

## Test
`python -m unittest discover tests` (ffmpeg লাগে; নকল ComfyUI সার্ভার ব্যবহার করে)
