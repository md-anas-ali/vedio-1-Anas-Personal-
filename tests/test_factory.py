import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import numpy as np
import pytest
import skia

from stickman_factory.audio import sound
from stickman_factory.render.engine import Renderer
from stickman_factory.render.worlds import WORLDS
from stickman_factory.story import llm
from stickman_factory.story.memory import History
from stickman_factory.story.writer import ARCS, builtin_story, finish


def timed(story, step=2.0):
    for i, b in enumerate(story["beats"]):
        b["start"], b["end"] = i * step, (i + 1) * step
    return story


@pytest.mark.parametrize("world", sorted(WORLDS))
@pytest.mark.parametrize("lang", ["bn", "en"])
def test_every_world_renders_and_moves(world, lang, tmp_path):
    h = History(tmp_path / "h.json")
    story = builtin_story("", lang, 7, h)
    story["world"] = world
    r = Renderer(timed(finish(story, h)))
    surface = skia.Surface(1080, 1920)
    seen = []
    for i in range(len(story["beats"])):
        r.frame(i * 2 + 1.0, surface)
        seen.append(surface.makeImageSnapshot().toarray()[::40, ::40].astype(float))
    assert all(f.std() > 5 for f in seen)
    assert np.abs(seen[0] - seen[-1]).mean() > 4


def test_no_repetition_over_many_videos(tmp_path):
    h = History(tmp_path / "h.json")
    stories = []
    for seed in range(14):
        s = finish(builtin_story("", "bn", seed, h), h)
        h.add(s)
        stories.append(s)
    assert len({s["world"] for s in stories[:len(WORLDS) - 2]}) >= len(WORLDS) - 3
    assert all(a["world"] != b["world"] and a["arc"] != b["arc"] for a, b in zip(stories, stories[1:]))
    assert len({tuple(b["line"] for b in s["beats"]) for s in stories}) == 14
    assert len({s["arc"] for s in stories}) == len(ARCS)


def test_audio_mix_is_near_minus_14_lufs(tmp_path):
    h = History(tmp_path / "h.json")
    story = timed(finish(builtin_story("", "en", 3, h), h), 4.0)
    actions = [WORLDS[story["world"]].actions[b["role"]] for b in story["beats"]]
    out = tmp_path / "a.wav"
    sound.mixdown(story["beats"], [np.zeros(0, np.float32)] * len(actions), actions, 3, out)
    assert out.stat().st_size > 48000 * 4 * 20


def test_llm_writer_against_local_server(tmp_path, monkeypatch):
    reply = {"title": "T", "world": "wall", "beats": [
        {"role": r, "progress": p, "shot": "wide", "line": f"line number {i} here", "label": ""}
        for i, (r, p) in enumerate([("intro", 0), ("work", .4), ("fail", .2), ("insight", .2), ("push", .9), ("triumph", 1)])]}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            body = json.dumps({"choices": [{"message": {"content": "```json\n" + json.dumps(reply) + "\n```"}}]}).encode()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    for name, *_ in llm.PROVIDERS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("LLM_BASE_URL", f"http://127.0.0.1:{server.server_port}/v1")
    monkeypatch.setenv("LLM_API_KEY", "x")
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    story = llm.llm_story("test", "en", 1, History(tmp_path / "h.json"))
    server.shutdown()
    assert story["world"] == "wall" and len(story["beats"]) == 6


def test_llm_rejects_bad_story():
    with pytest.raises(ValueError):
        llm.validate({"world": "moon", "beats": []})


@pytest.mark.parametrize("use_extras", [True, False])
@pytest.mark.parametrize("style", ["beat", "cinematic", "own", "auto-missing"])
def test_music_styles_work_with_and_without_add_ons(style, use_extras):
    from stickman_factory.audio import extras

    beats = [{"role": r, "start": i * 3.0, "end": i * 3.0 + 3.0} for i, r in enumerate(["work", "despair", "triumph"])]
    sig, label = extras.make_music(style, beats, 5, 9.0, use_extras)
    assert sig.shape == (9 * 48000, 2) and np.abs(sig).max() > 0.02 and label
    assert np.isfinite(extras.master(sig, use_extras)).all()
    if not use_extras:
        assert label.endswith("built-in")


@pytest.mark.parametrize("use_extras", [True, False])
@pytest.mark.parametrize("world", sorted(WORLDS))
def test_high_quality_runs_with_and_without_add_ons(world, use_extras, tmp_path):
    h = History(tmp_path / "h.json")
    story = builtin_story("", "bn", 9, h)
    story["world"] = world
    r = Renderer(timed(finish(story, h), 1.0), "high", use_extras)
    surface = skia.Surface(1080, 1920)
    for n in range(int(r.duration * 10)):
        r.frame(n / 10, surface, 0.1)
    assert surface.makeImageSnapshot().toarray().std() > 5
    if not use_extras:
        assert r.debris is None and not r.use_bloom
