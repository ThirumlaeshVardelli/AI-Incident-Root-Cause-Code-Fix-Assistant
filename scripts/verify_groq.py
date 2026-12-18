"""Authenticated Groq smoke test using exclusively synthetic data."""

import os
from pathlib import Path

import httpx
from dotenv import load_dotenv
from pydantic import BaseModel

from backend.provider import ProviderFailure, infer


class Probe(BaseModel):
    answer: int


def verify():
    load_dotenv(Path(".env"))
    endpoint = "https://api.groq.com/openai/v1"
    key = os.getenv("LLM_KEY")
    model = os.getenv("LLM_MODEL")
    if not key or not model or os.getenv("LLM_URL", "").rstrip("/") != endpoint:
        raise ProviderFailure(
            "Groq preflight requires LLM_KEY, LLM_MODEL and the Groq v1 LLM_URL"
        )
    try:
        response = httpx.get(
            endpoint + "/models", headers={"Authorization": "Bearer " + key}, timeout=15
        )
        if not response.is_success:
            raise ProviderFailure(f"Model list HTTP {response.status_code}")
        if not any(item.get("id") == model for item in response.json()["data"]):
            raise ProviderFailure("Configured model unavailable for this credential")
    except (ValueError, KeyError, TypeError, AttributeError, httpx.HTTPError):
        raise ProviderFailure("Model list unavailable or unreadable") from None
    context = {"question": "How many seconds are in two minutes?"}
    if infer(Probe, "Answer the supplied question.", context)["answer"] != 120:
        raise ProviderFailure("Incorrect structured probe result")
    return context["usage"]


if __name__ == "__main__":
    try:
        print("Groq structured chat verified", verify())
    except ProviderFailure as exc:
        raise SystemExit(str(exc)) from None
