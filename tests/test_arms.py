from backend import debugger as d
from evaluation.arms import arms


def test_isolation(monkeypatch):
    calls = []
    monkeypatch.setattr(d, "retrieve", lambda *a: [])
    monkeypatch.setattr(
        d,
        "infer",
        lambda schema, prompt, payload: (
            calls.append(payload)
            or {"issues": [], "status": "clear", "candidate_test": ""}
        ),
    )
    for arm in arms.values():
        arm(d.Request(files={"a.py": "x=1"}, consent=True, retries=0), {"requests": 0})
    assert [("evidence" in c, "diagnostics" in c) for c in calls] == [
        (False, False),
        (True, False),
        (True, True),
        (True, True),
    ]


def test_metrics_and_privacy(monkeypatch):
    from evaluation import compare
    from evaluation.metrics import comparison
    from evaluation.programs import suite

    cases = suite()
    assert len(cases) == 100 and sum(len(c.labels) for c in cases) == 95
    assert all(
        "test_private.py" not in c.files and c.hidden not in c.files.values()
        for c in cases
    )
    case = suite(True)[0]
    assert case not in cases
    monkeypatch.setattr(
        compare,
        "run",
        lambda f: {
            "code": 0,
            "passed": ["test_private.py::test_defect", "test_private.py::test_control"],
            "failed": [],
            "seconds": 1,
        },
    )
    rows = []
    for arm in arms:
        issues = (
            []
            if arm == "A"
            else [{"path": "service.py", "line": 2, "old": "x+4", "new": "x-4"}]
        )
        r = compare.grade(case, {"issues": issues})
        r.update(
            arm=arm,
            id=1,
            model="fixture",
            digest="test",
            budget=1,
            status="issues",
            issues=issues,
            usage={"input": 1, "output": 1, "tokens": 2, "requests": 1, "wait": 0},
            category="pilot",
            latency=2,
        )
        rows.append(r)
    assert "metrics" not in comparison(rows[:3], 1)
    report = comparison(rows, 1)
    assert report["points"] == 100 and report["relative"] is None
    assert report["metrics"]["D"]["f1"] == 1 and report["metrics"]["A"]["verified"] == 0


def test_resume_keeps_submitted(monkeypatch):
    from backend.db import Study, engine
    from evaluation import compare

    Study.__table__.create(engine, checkfirst=True)
    monkeypatch.setenv("LLM_MODEL", "dummy")
    calls = []

    def adapter(req, usage):
        assert "test_private.py" not in req.files
        calls.append(1)
        return {"status": "clear", "issues": []}

    for arm in arms:
        monkeypatch.setitem(arms, arm, adapter)
    monkeypatch.setattr(compare, "grade", lambda c, d: {"success": False})
    compare.execute(True, graders=2)
    compare.execute(True)
    assert len(calls) == 4


def test_archived_review():
    import json
    from pathlib import Path

    from evaluation.metrics import comparison

    rows = json.loads(
        Path("evaluation/comparison_pilot1.json").read_text(encoding="utf8")
    )["rows"]
    measured = comparison(rows, 1)
    assert measured["complete"] and all(
        m["root_cause"] == 1 for m in measured["metrics"].values()
    )
    rows[0]["issues"][0]["cause"] = "different explanation"
    assert comparison(rows, 1)["metrics"]["A"]["root_cause"] is None


def test_persistent_pause(monkeypatch):
    from backend.db import Study, engine
    from evaluation import compare

    Study.__table__.create(engine, checkfirst=True)
    monkeypatch.setenv("LLM_MODEL", "dummy")
    monkeypatch.setattr(compare, "cooldown", lambda: compare.time.time() + 60)
    monkeypatch.setitem(arms, "A", lambda *a: 1 / 0)
    compare.execute()
    assert not compare.read("final1")


def test_runner_lock_and_status(tmp_path, monkeypatch):
    import pytest

    from backend.db import Study, engine
    from evaluation import compare

    Study.__table__.create(engine, checkfirst=True)
    lock = tmp_path / "guard"
    with compare.exclusive(lock), pytest.raises(SystemExit), compare.exclusive(lock):
        pytest.fail("double writer")
    with compare.exclusive(lock):
        pass
    for number, arm in list(compare.slots(100))[:36]:
        compare.save(f"trial-{number}-{arm}", "trial", {"success": False})
    compare.save("trial-10-B", "trial", {"submitted": True})
    counts, pending = compare.progress("trial")
    assert (
        set(counts.values()) == {9}
        and len(pending) == 364
        and pending[0] == "trial-10-B"
    )
    path = tmp_path / "progress.md"
    compare.checkpoint("trial", path)
    assert "364 remaining" in path.read_text()


def test_recover_grading_interruption(monkeypatch):
    import pytest

    from evaluation import compare

    monkeypatch.setenv("LLM_MODEL", "offline")
    calls = []

    def adapter(req, usage):
        calls.append(req.details)
        return {"status": "clear", "issues": []}

    for arm in arms:
        monkeypatch.setitem(arms, arm, adapter)

    def broken(case, data):
        raise RuntimeError("interrupted")

    monkeypatch.setattr(compare, "grade", broken)
    with pytest.raises(RuntimeError, match="interrupted"):
        compare.execute(True, budget=2)
    monkeypatch.setattr(compare, "grade", lambda c, d: {"success": False})
    compare.execute(True, budget=2)
    assert len(calls) == 4 and len(compare.read("pilot2")) == 4
