import hashlib
import json
from contextlib import nullcontext

import pytest

from evaluation import finalize as f
from evaluation import supervise as s


def test_supervisor(monkeypatch):
    actions = []
    monkeypatch.setattr(s, "exclusive", nullcontext)
    monkeypatch.setattr(
        s, "progress", lambda name: ({}, ["slot"] if name == "final1" else [])
    )
    monkeypatch.setattr(s, "restart", lambda: actions.append("start"))
    monkeypatch.setattr(s, "cooldown", lambda: 1e12)
    assert "deadline" in s.tick()
    monkeypatch.setattr(s, "cooldown", lambda: 0)
    monkeypatch.setattr(s, "docker_ready", lambda: False)
    assert "Docker" in s.tick()
    assert not actions
    monkeypatch.setattr(s, "docker_ready", lambda: True)
    s.tick()
    assert actions == ["start"]
    monkeypatch.setattr(s, "progress", lambda name: ({}, []))
    monkeypatch.setattr(s, "read", lambda name: [])
    assert s.tick() == "waiting for evaluations"


def test_active_writer(tmp_path, monkeypatch):
    lock = tmp_path / "test.local"
    acquire = s.exclusive
    monkeypatch.setattr(s, "exclusive", lambda: acquire(lock))
    with acquire(lock):
        assert s.tick() == "writer active"


def fixture_rows():
    cases = f.suite()
    digest = hashlib.sha256(repr(cases).encode()).hexdigest()
    for c in cases:
        for arm in "ABCD":
            found = c.id == 1
            proposals = (
                [{"path": p, "line": n, "cause": "example"} for p, _, n, _ in c.labels]
                if found
                else []
            )
            yield {
                "id": c.id,
                "arm": arm,
                "digest": digest,
                "budget": 1,
                "submitted": True,
                "model": "fixture",
                "status": "fixture",
                "issues": proposals,
                "category": c.category,
                "success": found and arm == "D",
                "usage": {
                    "tokens": 1,
                    "input": 1,
                    "output": 0,
                    "requests": 1,
                    "reported": 1,
                    "wait": 0,
                },
                "tp": len(proposals),
                "fp": 0,
                "bugs": len(c.labels),
                "applicable": found,
                "compiled": found,
                "file_hits": 0,
                "function_hits": 0,
                "control": False,
                "bug_passes": 0,
                "failed": [],
                "latency": 1,
                "validation": 1,
            }


def test_masked_end_to_end(tmp_path, monkeypatch):
    rows = list(fixture_rows())
    calls = []

    def judge(schema, prompt, context):
        items = context["items"]
        for item in items:
            assert set(item) == {
                "item",
                "program",
                "contract",
                "path",
                "line",
                "target",
                "symbol",
                "explanations",
            }
            assert "test_private.py" not in item["program"]
        calls.append(len(items))
        return {
            "decisions": [
                {
                    "item": i,
                    "verdict": "uncertain" if i == 0 else "no",
                    "reason": "fixture explanation",
                }
                for i in range(len(items))
            ]
        }

    monkeypatch.setattr(f, "infer", judge)
    monkeypatch.setattr(f, "cooldown", lambda: 0)
    monkeypatch.setenv("LLM_MODEL", "fixture")
    assert "waiting" in f.finalize(rows[:-1], tmp_path)
    assert not calls
    assert "manual" in f.finalize(rows, tmp_path)
    assert not (tmp_path / "comparison_final1.json").exists()
    path = tmp_path / "ambiguous_final1.local"
    queue = json.loads(path.read_text())
    assert len(queue) == 1 and queue[0]["correct"] is None and "arm" not in queue[0]
    queue[0]["correct"] = False
    path.write_text(json.dumps(queue))
    assert f.finalize(rows, tmp_path) == "complete"
    assert f.finalize(rows, tmp_path) == "complete"
    assert calls == [4]
    report = f.load(tmp_path / "comparison_final1.json")
    assert report["assessment"]["counts"] == {
        "automated": 3,
        "manual": 1,
        "missing_citation": 376,
    }
    assert report["paired_ids"]["D only"] == [1]
    assert report["relative"] is None
    assert report["differences"]["verified"]["relative_percent"] is None
    assert report["differences"]["verified"]["absolute"] == pytest.approx(1 / 90)
    assert (tmp_path / "comparison_final1.md").is_file()
    rows[0]["model"] = "changed"
    with pytest.raises(ValueError):
        f.finalize(rows, tmp_path)


def test_integrity_before_release():
    from evaluation.audit import MODEL, audit

    rows = list(fixture_rows())
    cases = f.suite()
    for r in rows:
        c = cases[r["id"] - 1]
        r.update(
            model=MODEL,
            temperature=0,
            contract=c.contract,
            files=c.files,
            fn=len(c.labels) - r["tp"],
            passed=[],
            applicable=False,
            success=False,
        )
    assert audit(rows) == 400
    with pytest.raises(ValueError):
        audit(rows[:-1])
    with pytest.raises(ValueError):
        audit(rows[:-1] + [rows[0]])
    rows[0]["model"] = "different"
    with pytest.raises(ValueError):
        audit(rows)
    rows[0].update(model=MODEL, success=True)
    with pytest.raises(ValueError):
        audit(rows)


def test_post_report_once(tmp_path, monkeypatch):
    from scripts import release_checks as checks

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(checks, "RECEIPT", tmp_path / "receipt.local")
    calls = []
    monkeypatch.setattr(checks, "verify", lambda: calls.append(1) or {"offline": True})
    checks.finish()
    checks.finish()
    assert calls == [1]
    assert "passed" in checks.RECEIPT.read_text()
