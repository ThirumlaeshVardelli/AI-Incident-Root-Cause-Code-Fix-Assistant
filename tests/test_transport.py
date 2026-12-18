import json

import httpx
import pytest

from backend.provider import ProviderFailure, infer
from backend.schemas import Edit


@pytest.fixture
def provider(monkeypatch):
    monkeypatch.setenv("LLM_URL", "https://example.invalid/v1")
    monkeypatch.setenv("LLM_KEY", "")
    monkeypatch.setenv("LLM_MODEL", "fixture")
    monkeypatch.setattr("backend.provider.time.sleep", lambda _: None)


def response(data):
    return httpx.Response(
        200,
        json={
            "usage": {"total_tokens": 10},
            "choices": [{"message": {"content": json.dumps(data)}}],
        },
    )


def test_retry(provider, monkeypatch):
    proposal = {
        "path": "src.py",
        "old": "1",
        "new": "2",
        "reason": "fixture",
        "expected": "two",
        "risks": "unknown",
    }
    replies = iter([httpx.Response(429), response({}), response(proposal)])
    monkeypatch.setattr(httpx, "post", lambda *args, **kw: next(replies))
    state = {}
    assert infer(Edit, "", state) == proposal
    assert state["usage"] == {"requests": 3, "reported": 2, "tokens": 20}


def test_no_fallback(provider, monkeypatch):
    def fail(*args, **kw):
        raise httpx.ReadTimeout("unavailable")

    monkeypatch.setattr(httpx, "post", fail)
    state = {}
    with pytest.raises(ProviderFailure):
        infer(Edit, "", state)
    assert state["usage"]["requests"] == 3


def test_long_cooldown_stops_immediately(provider, monkeypatch):
    monkeypatch.setattr(
        httpx,
        "post",
        lambda *a, **k: httpx.Response(429, headers={"Retry-After": "864"}),
    )
    state = {}
    with pytest.raises(ProviderFailure, match="864 seconds"):
        infer(Edit, "", state)
    assert state["usage"]["requests"] == 1


def test_final_attempt_honors_cooldown(provider, monkeypatch):
    replies = iter(
        [
            httpx.Response(503),
            httpx.Response(503),
            httpx.Response(429, headers={"Retry-After": "864"}),
        ]
    )
    monkeypatch.setattr(httpx, "post", lambda *a, **k: next(replies))
    with pytest.raises(ProviderFailure, match="864 seconds"):
        infer(Edit, "", {})
