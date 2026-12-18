import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from backend.approvals import Approval, approve, digest
from backend.main import live_benchmark
from backend.retrieval import clean, embedding_endpoint
from backend.schemas import Input
from evaluation.publish_summary import restore_quota_cases, verified_export


def test_credential_boundaries(monkeypatch):
    monkeypatch.setenv("LLM_URL", "https://chat.example.invalid/v1")
    monkeypatch.setenv("EMBED_URL", "https://other.example.invalid/v1")
    monkeypatch.delenv("EMBED_KEY", raising=False)
    with pytest.raises(ValueError, match="Separate"):
        embedding_endpoint()
    monkeypatch.setenv("EMBED_KEY", "test")
    assert embedding_endpoint()[1] == "test"
    monkeypatch.setenv("EMBED_URL", "http://untrusted.example.invalid")
    with pytest.raises(ValueError):
        embedding_endpoint()
    assert clean("gsk_" + "sensitive") == "[redacted]"


@pytest.mark.parametrize("branch", ["a/../b", "bad.lock", "a//b", "bad.", "a/.hidden"])
def test_invalid_branch(branch):
    with pytest.raises(ValidationError):
        Input(title="t", service="s", branch=branch)


def test_changed_branch_revokes_dependents():
    row = SimpleNamespace(
        data={"url": "https://github.com/example/project", "branch": "main"},
        result={"patch": {"diff": "change"}},
        status="Resolved",
        decision="Approved",
    )

    def request(action, target="fix"):
        return Approval(action=action, target=target, digest=digest(row), confirm=True)

    for action in ["branch", "commit", "pull_request"]:
        approve(row, request(action))
    approve(row, request("branch", "other"))
    assert list(row.result["approvals"]) == ["branch"]
    with pytest.raises(HTTPException):
        approve(row, request("pull_request"))


def test_partial_results_are_never_displayed(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    directory = Path("evaluation")
    directory.mkdir()
    (directory / "live_summary.json").write_text(
        json.dumps(
            {"incidents": 30, "cases": [], "strict_repairs": 0, "extra_tests": 0}
        )
    )
    assert live_benchmark() is None
    with pytest.raises(ValueError):
        verified_export([])


def test_recovery_only_replaces_unanswered_quota_failures():
    old = {
        "id": 0,
        "error": "HTTP 429",
        "usage": {"reported": 0, "requests": 3, "tokens": 0},
        "attempts": 0,
        "seconds": 4,
    }
    new = {"id": 0, "usage": {"reported": 2, "requests": 2, "tokens": 12}, "seconds": 6}
    restored = restore_quota_cases([old], [new])
    assert restored[0]["usage"]["requests"] == 5
    assert restored[0]["seconds"] == 10
    with pytest.raises(ValueError):
        restore_quota_cases(restored, [new])


def test_dashboard_rejects_inconsistent_aggregate(monkeypatch, tmp_path):
    report = json.loads(Path("evaluation/live_summary.json").read_text())
    assert live_benchmark()["strict_repairs"] == report["strict_repairs"]
    monkeypatch.chdir(tmp_path)
    Path("evaluation").mkdir()
    report["strict_repairs"] += 1
    Path("evaluation/live_summary.json").write_text(json.dumps(report))
    assert live_benchmark() is None
