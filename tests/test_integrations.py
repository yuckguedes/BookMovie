"""Peças compartilhadas pelas integrações: acesso HTTP com nova tentativa e cache em memória."""

import io
import json
import urllib.error

import pytest

from bookmovie.integrations import cache, http


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def test_get_json_retries_temporary_failures(monkeypatch):
    calls = []

    def fake_urlopen(request, timeout):
        calls.append(request.full_url)
        if len(calls) == 1:
            raise urllib.error.URLError("a rede caiu")
        return FakeResponse(json.dumps({"ok": True}).encode())

    monkeypatch.setattr(http.urllib.request, "urlopen", fake_urlopen)
    assert http.get_json("https://api.exemplo.test/a", params={"q": "duna"}, attempts=2) == {"ok": True}
    assert calls == ["https://api.exemplo.test/a?q=duna"] * 2


def test_get_json_does_not_retry_request_errors(monkeypatch):
    calls = []

    def fake_urlopen(request, timeout):
        calls.append(1)
        raise urllib.error.HTTPError(request.full_url, 404, "Not Found", {}, None)

    monkeypatch.setattr(http.urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(http.ExternalAPIError) as info:
        http.get_json("https://api.exemplo.test/a", attempts=3)
    assert info.value.status == 404
    assert len(calls) == 1


def test_get_json_gives_up_after_server_errors(monkeypatch):
    def fake_urlopen(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 503, "Unavailable", {}, None)

    monkeypatch.setattr(http.urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(http.ExternalAPIError) as info:
        http.get_json("https://api.exemplo.test/a", attempts=2)
    assert info.value.status == 503


def test_ttl_cache_expires_and_keeps_a_maximum_size(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(cache.time, "monotonic", lambda: now[0])
    store = cache.TTLCache(ttl_seconds=10, max_size=2)
    store.set("a", 1)
    store.set("b", 2)
    store.set("c", 3)
    assert store.get("a") is None  # o mais antigo saiu
    assert (store.get("b"), store.get("c")) == (2, 3)
    now[0] += 11
    assert store.get("b") is None  # venceu
