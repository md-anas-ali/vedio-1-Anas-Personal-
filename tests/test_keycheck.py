import io
import urllib.error

import pytest

from stickman_factory import keycheck


@pytest.mark.parametrize("code,body,ok", [
    (200, "", True), (401, "", False), (403, "", False), (400, "API key not valid", False),
    (400, "bad request", True), (429, "", True), (500, "", True), (None, "", True),
])
def test_only_a_wrong_key_is_rejected(monkeypatch, code, body, ok):
    def urlopen(req, timeout):
        if code is None:
            raise OSError("no network")
        if code != 200:
            raise urllib.error.HTTPError(req.full_url, code, "x", {}, io.BytesIO(body.encode()))
        return io.BytesIO()

    monkeypatch.setattr(keycheck.urllib.request, "urlopen", urlopen)
    keycheck.key_ok.cache_clear()
    assert keycheck.key_ok("GROQ_API_KEY", "https://x", "k") is ok
    keycheck.key_ok.cache_clear()
