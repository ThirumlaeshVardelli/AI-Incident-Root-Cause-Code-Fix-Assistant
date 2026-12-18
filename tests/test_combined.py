"""Mock only the chat service. Run the real graph, retrieval and Docker."""

import json
from pathlib import Path

import httpx
import pytest

from backend.db import Incident, Session
from backend.schemas import Input
from backend.workflow import investigate


@pytest.mark.skipif(
    not Path(".models/model_quint8_avx2.onnx").exists(),
    reason="Run scripts/embeddings.py first",
)
def test_refine_with_real_container(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "mock-only")
    monkeypatch.setenv("LLM_URL", "https://example.invalid/v1")
    monkeypatch.setenv("LLM_KEY", "")
    monkeypatch.delenv("EMBED_MODEL", raising=False)
    files = {
        "invoice.py": "def payable(total,credit):\n    return total + credit\n",
        "stock.py": "def remaining(n):\n    return n-1\n",
    }
    checks = {
        "test_invoice.py": "from invoice import payable\ndef test_discount():assert payable(7,3)==4\ndef test_control():assert payable(10,0)==10\n"
    }
    with Session() as db:
        row = Incident(
            data=Input(
                title="Invoice credits increase payable amount",
                service="invoice",
                live=True,
            ).model_dump(),
            repo={"files": files},
        )
        db.add(row)
        db.commit()
        key = row.id
    cause = {
        "line": 2,
        "sufficient": True,
        "explanation": "Credits added",
        "functions": ["payable"],
        "affected": ["invoice.py"],
        "alternatives": [],
        "missing": [],
        "confidence": 0.91,
    }
    edit = {
        "path": "invoice.py",
        "old": "total + credit",
        "new": "4",
        "reason": "fixture",
        "expected": "net",
        "risks": "regression",
    }
    answers = iter([cause, edit, dict(edit, new="total - credit")])

    def post(url, **options):
        assert url == "https://example.invalid/v1/chat/completions"
        content = options["json"]["messages"][1]["content"]
        assert "test_invoice.py" not in content or "validation" in content
        return httpx.Response(
            200,
            json={
                "usage": {"total_tokens": 12},
                "choices": [{"message": {"content": json.dumps(next(answers))}}],
            },
        )

    monkeypatch.setattr(httpx, "post", post)
    investigate(key, True, checks)
    with Session() as db:
        row = db.get(Incident, key)
        assert row.status == "Resolved", row.stages
        assert row.history[0]["regressions"]
        assert row.history[1]["verified"]
        assert row.result["usage"]["tokens"] == 36
