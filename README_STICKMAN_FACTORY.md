# Isolated Stickman Motivational Factory

This package is intentionally **isolated** from `MICROFLOW-main` so workflows, state files, and outputs never collide inside a shared repository.

## Layout
- `.github/workflows/stickman_factory.yml` — Scheduled & manual GitHub Actions runner (`stickman-factory-*` concurrency lock).
- `stickman_factory/agents/idea_mixer.py` — Diverse emotion/setting/twist mixer, archetype rotation, and required LangGraph director.
- `stickman_factory/schemas/scene.schema.json` — Strict JSON contract between agents and renderer.
- `stickman_factory/renderer/canvas_engine.py` — Frame generator supporting multiple 9:16 archetypes.
- `stickman_factory/audio/mixer.py` — Audio bed synthesizer and FFmpeg MP4 muxer.
- `stickman_factory/qa/critic.py` — Automated frame/luma/file sanity gate with retry support.
- `stickman_factory/state/history.json` — Anti-repeat ledger (`recent_archetypes`, `recent_palettes`, `recent_topic_hashes`).

## Setup
FreeLLMAPI runs inside the GitHub Actions job (pinned v0.16.72) and stops when the run ends. No server is needed.

In GitHub: Settings > Secrets and variables > Actions.

| Name | Type | Required |
|---|---|---|
| `GROQ_API_KEY`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`, `CEREBRAS_API_KEY`, `MISTRAL_API_KEY` | Secret | at least one |
| `LLM_MODEL` | Variable | no, overrides the booster |
| `BOOSTER` | Variable | no, on by default (`fusion`: several models, then one merged answer); `off` uses `auto:smart` |
| `BROWSER` | Variable | no, on by default (Crawl4AI reads Wikipedia on the topic); `off` disables |
| `RESEARCH_URL` | Variable | no |
| `REDIS_URL` | Secret | no |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_HOST` | Secret | no |

Fallback to the next model is done by FreeLLMAPI. Add two or more provider keys so fallback has another provider.

Enable **Read and write permissions** for `GITHUB_TOKEN`, then run the workflow.
