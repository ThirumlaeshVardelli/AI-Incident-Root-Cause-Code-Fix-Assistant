import httpx
import pytest

from scripts import verify_groq as probe


def test_wrong_endpoint_never_sends_key(monkeypatch):
    monkeypatch.setenv("LLM_URL", "https://example.invalid")
    monkeypatch.setenv("LLM_KEY", "fixture")
    monkeypatch.setenv("LLM_MODEL", "mock")
    monkeypatch.setattr(httpx, "get", lambda *a, **k: pytest.fail("Unexpected request"))
    with pytest.raises(probe.ProviderFailure):
        probe.verify()


def test_model_unavailable(monkeypatch):
    monkeypatch.setenv("LLM_URL", "https://api.groq.com/openai/v1")
    monkeypatch.setenv("LLM_KEY", "fixture")
    monkeypatch.setenv("LLM_MODEL", "mock")
    monkeypatch.setattr(
        httpx, "get", lambda *a, **k: httpx.Response(200, json={"data": []})
    )
    monkeypatch.setattr(probe, "infer", lambda *a: pytest.fail("Unexpected chat call"))
    with pytest.raises(probe.ProviderFailure, match="unavailable"):
        probe.verify()
