import io
import urllib.error

import pytest

from stickman_factory.free import failover


def fake(monkeypatch, ids, chat, keys=("A", "B")):
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.setattr(failover, "endpoints", lambda: [("GROQ_API_KEY", "u", k, []) for k in keys])
    monkeypatch.setattr(failover, "models", lambda *a: list(ids))
    monkeypatch.setattr(failover, "chat", chat)


def http_error(code):
    return urllib.error.HTTPError("u", code, "x", {}, io.BytesIO())


def test_every_model_of_every_key_is_tried_smallest_last(monkeypatch):
    seen = []

    def chat(base, key, model, prompt):
        seen.append((key, model))
        raise http_error(429)

    ids = ["m-8b", "m-120b", "m-70b", "x-mini", "a", "b", "c"]
    fake(monkeypatch, ids, chat)
    with pytest.raises(SystemExit, match="14 of 14"):
        failover.first_success("p", lambda r: r, log=lambda m: None)
    assert len(set(seen)) == 14
    assert seen[0] == ("A", "m-120b") and seen[1] == ("B", "m-120b")
    assert {m for _, m in seen[-4:]} == {"m-8b", "x-mini"}


def test_refused_key_is_dropped_and_other_key_wins(monkeypatch):
    seen = []

    def chat(base, key, model, prompt):
        seen.append(key)
        if key == "A":
            raise http_error(403)
        if model != "f":
            raise ValueError("bad json")
        return "done"

    fake(monkeypatch, list("abcdef"), chat)
    assert failover.first_success("p", lambda r: r, log=lambda m: None) == "done"
    assert seen.count("A") == 3


def test_bad_scene_moves_to_next_model(monkeypatch):
    fake(monkeypatch, ["a", "b"], lambda b, k, m, p: m, keys=("A",))

    def use(reply):
        if reply == "a":
            raise ValueError("broken scene")
        return reply

    assert failover.first_success("p", use, log=lambda m: None) == "b"


def test_gemini_is_not_mistaken_for_a_mini_model():
    ids = ["gemini-3.1-flash-lite", "gpt-5-mini", "gemini-3.8-flash", "gemini-2.5-flash"]
    assert failover.rank(ids, ["flash"])[:2] == ["gemini-3.8-flash", "gemini-2.5-flash"]
